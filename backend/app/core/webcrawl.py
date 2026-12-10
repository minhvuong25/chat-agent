"""Read the shop's own website into the knowledge base.

A source is a page URL or a sitemap.xml. Each source becomes one knowledge file `web-<host>-<id8>.web.md`
(source label "web: <host>"); product prices found in JSON-LD are written as 'name (sku) | 159000đ' lines so the
price-conflict detector can compare them with the product list and documents.
ponytail: plain HTTP fetch, no JavaScript rendering (a page built only by JS shows little text); a WordPress REST URL (…/wp-json/wp/v2/posts) is read as JSON; no robots.txt check
because the owner points us at their own site.
"""
import asyncio, json, re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree as ET

import httpx
from sqlalchemy import select

from ai.rag import policy_search as kb
from core import tenancy
from core.clarify import scan_prices
from core.netsafe import fetch
from db.database import async_session_maker
from db.models.integrations import WebSource

MAX_PAGES = 30
MAX_CHARS_PAGE = 15000
SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "form", "aside", "iframe", "template"}
BLOCK = {"p", "div", "li", "br", "tr", "section", "article", "h1", "h2", "h3", "h4", "table", "ul", "ol", "dd", "dt"}


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self.ld, self._skip, self._in_title, self._in_ld, self._h = [], "", [], 0, False, False, ""

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("type", "").lower() == "application/ld+json":
            self._in_ld = True
            self.ld.append("")
        elif tag in SKIP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in ("h1", "h2", "h3"):
            self.parts.append("\n# ")
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
        elif tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_ld:
            self.ld[-1] += data
        elif self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def _products(node) -> list[dict]:
    """Schema.org Product entries anywhere in a JSON-LD document."""
    out = []
    if isinstance(node, list):
        for n in node:
            out += _products(n)
    elif isinstance(node, dict):
        t = node.get("@type")
        if t == "Product" or (isinstance(t, list) and "Product" in t):
            out.append(node)
        for k in ("@graph", "itemListElement", "mainEntity"):
            if k in node:
                out += _products(node[k])
        if isinstance(node.get("item"), (dict, list)):
            out += _products(node["item"])
    return out


def _price_line(p: dict) -> str | None:
    offers = p.get("offers")
    offer = offers[0] if isinstance(offers, list) and offers else offers
    if not isinstance(offer, dict):
        return None
    cur = str(offer.get("priceCurrency") or "VND").upper()
    try:
        price = int(round(float(str(offer.get("price") or offer.get("lowPrice")).replace(",", ""))))
    except (TypeError, ValueError):
        return None
    if cur != "VND" or price <= 0:
        return None
    sku = f" ({p['sku']})" if p.get("sku") else ""
    return f"{p.get('name', '').strip()}{sku} | {price}đ"


def html_to_text(html: str) -> tuple[str, str, list[str]]:
    """-> (title, markdown-ish text, product price lines)"""
    pg = _Page()
    pg.feed(html)
    text = re.sub(r"[ \t\xa0]+", " ", "".join(pg.parts))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()[:MAX_CHARS_PAGE]
    prices = []
    for raw in pg.ld:
        try:
            prices += [l for p in _products(json.loads(raw)) if (l := _price_line(p))]
        except ValueError:
            pass
    return " ".join(pg.title.split()), text, prices


async def sitemap_urls(client, url: str, depth: int = 0) -> list[str]:
    root = ET.fromstring((await fetch(client, url)).content)
    locs = [e.text.strip() for e in root.iter() if e.tag.endswith("}loc") or e.tag == "loc" if e.text]
    if root.tag.endswith("sitemapindex") and depth == 0:  # one level of nesting is enough for shop sites
        out = []
        for child in locs[:5]:
            out += await sitemap_urls(client, child, 1)
        return out
    return locs


def _render(url: str, got) -> str:
    out = [f"> Nguồn web: {url}\n"]
    for u, (title, text, prices) in got:
        out.append(f"# {title or u}\n> {u}\n\n{text}\n")
        if prices:
            out.append("\n".join(prices) + "\n")
    return "\n".join(out)


async def wp_posts(client, url: str) -> list[tuple[str, tuple[str, str, list[str]]]]:
    """WordPress REST list (…/wp-json/wp/v2/posts or /pages): covers posts missing from the sitemap."""
    sep = "&" if "?" in url else "?"
    items = (await fetch(client, f"{url}{sep}per_page={MAX_PAGES}&_fields=link,title,content")).json()
    out = []
    for it in items if isinstance(items, list) else []:
        _, text, prices = html_to_text(it.get("content", {}).get("rendered", ""))
        title = html_to_text(f"<title>{it.get('title', {}).get('rendered', '')}</title>")[0]
        out.append((it.get("link", url), (title, text, prices)))
    return out


async def crawl(url: str, client: httpx.AsyncClient | None = None) -> tuple[str, int]:
    """Fetch the source and return (markdown for the knowledge file, pages read)."""
    own = client is None
    client = client or httpx.AsyncClient()
    try:
        host = urlparse(url).hostname
        if "/wp-json/" in urlparse(url).path:
            got = await wp_posts(client, url)
            if not got:
                raise ValueError("WordPress REST không trả bài viết nào")
            return _render(url, got), len(got)
        if urlparse(url).path in ("", "/"):  # bare homepage: auto-detect WordPress REST, then sitemap, then the page itself
            base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
            got = []
            for ep in ("posts", "pages"):
                try:
                    got += await wp_posts(client, f"{base}/wp-json/wp/v2/{ep}")
                except Exception:
                    break
            if got:
                return _render(url, got[:MAX_PAGES]), len(got[:MAX_PAGES])
            try:
                await fetch(client, f"{base}/sitemap.xml")
                url = f"{base}/sitemap.xml"
            except Exception:
                pass
        pages = [url]
        if urlparse(url).path.lower().endswith(".xml"):
            pages = [u for u in await sitemap_urls(client, url) if urlparse(u).hostname == host
                     and not re.search(r"\.(jpe?g|png|gif|webp|pdf|zip)$", u, re.I)][:MAX_PAGES]
        sem = asyncio.Semaphore(4)

        async def one(u):
            async with sem:
                try:
                    r = await fetch(client, urljoin(url, u))
                    if "html" not in r.headers.get("content-type", "html").lower():
                        return None
                    return u, html_to_text(r.text)
                except Exception:
                    return None  # one dead page must not sink the whole source

        got = [g for g in await asyncio.gather(*[one(u) for u in pages]) if g]
        if not got:
            raise ValueError("Không đọc được trang nào (kiểm tra URL, hoặc trang cần JavaScript)")
        out = [f"> Nguồn web: {url}\n"]
        for u, (title, text, prices) in got:
            out.append(f"# {title or u}\n> {u}\n\n{text}\n")
            if prices:
                out.append("\n".join(prices) + "\n")
        return "\n".join(out), len(got)
    finally:
        if own:
            await client.aclose()


def web_file(src: WebSource) -> str:
    host = re.sub(r"[^a-z0-9.-]", "", (urlparse(src.url).hostname or "site").lower())[:60]
    return f"web-{host}-{src.id[:8]}.web.md"


async def refresh(shop: str, source_id: str, client: httpx.AsyncClient | None = None) -> WebSource:
    async with async_session_maker() as s:
        src = await s.get(WebSource, source_id)
        if not src or src.shop_id != shop:
            raise KeyError(source_id)
        try:
            text, n = await crawl(src.url, client)
            d = kb.shop_dir(shop)
            d.mkdir(parents=True, exist_ok=True)
            (d / web_file(src)).write_text(text, encoding="utf-8")
            kb._chunks.cache_clear()
            src.status, src.error, src.pages = "ok", "", n
        except Exception as e:  # keep the last good file; just record why this refresh failed
            src.status, src.error = "error", str(e)[:300]
        src.last_fetched = src.edit_time = datetime.now()
        await s.commit()
        await s.refresh(src)
    await scan_prices(shop)
    if src.status == "ok":
        await starter_questions(shop, text)
    return src


async def starter_questions(shop: str, text: str) -> None:
    """First crawl of a shop with no starter chips: turn up to 4 page titles into questions. Never overwrites an owner's edits."""
    cfg = await tenancy.get_config(shop)
    if cfg.suggestions:
        return
    titles = list(dict.fromkeys(t.strip() for t in re.findall(r"^# (.{8,70})$", text, re.M)))[:4]  # ponytail: titles only, no ranking
    if titles:
        await tenancy.save_config(shop, suggestions="\n".join(f"Cho tôi hỏi về: {t}" for t in titles))


async def refresh_all(max_age_hours: int) -> None:
    """Refresh every source older than max_age_hours (used by the daily loop)."""
    cutoff = datetime.now().timestamp() - max_age_hours * 3600
    async with async_session_maker() as s:
        due = [(r.shop_id, r.id) for r in (await s.execute(select(WebSource))).scalars().all()
               if not r.last_fetched or r.last_fetched.timestamp() < cutoff]
    for shop, sid in due:
        await refresh(shop, sid)
