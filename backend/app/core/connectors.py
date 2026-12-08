"""Live product, price and stock from the shop's selling platform: WooCommerce, Haravan, Sapo, Shopify.

Each fetcher returns plain dicts {sku,name,category,price,stock,description,url,image}; stock -1 means "available, quantity
not tracked" (the bot then says in stock without inventing a number). The sync replaces the shop's product list and
stamps it as freshly confirmed. Credentials are stored Fernet-encrypted with a key derived from CHAT_JWT_SECRET.
ponytail: the API is the source of truth, so a price the owner picks from a document is overwritten at the next sync;
fix the price in the platform itself. Read-only scopes are enough for every platform.
"""
import base64, hashlib, html, json, re
from datetime import datetime
from urllib.parse import urlparse

import httpx
from cryptography.fernet import Fernet

from core.catalog import replace_products
from core.clarify import scan_prices
from core.config import settings
from core.netsafe import assert_public_url, fetch
from db.database import async_session_maker
from db.models.integrations import ShopConnector

PLATFORMS = {
    "woocommerce": ("key", "secret"),   # consumer key + consumer secret (read permission)
    "haravan": ("token",),              # private app access token (read_products, read_inventory)
    "sapo": ("key", "secret"),          # private app API key + secret
    "shopify": ("token",),              # custom app Admin API access token (read_products, read_inventory)
}
MAX_PRODUCTS = 5000


def _fernet() -> Fernet:
    if not settings.CHAT_JWT_SECRET:
        raise ValueError("CHAT_JWT_SECRET chưa được cấu hình")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"connector:" + settings.CHAT_JWT_SECRET.encode()).digest()))


def encrypt(creds: dict) -> str:
    return _fernet().encrypt(json.dumps(creds).encode()).decode()


def decrypt(blob: str) -> dict:
    return json.loads(_fernet().decrypt(blob.encode()))


def _clean(h: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(h or ""))).strip()[:1900]


def _price(v) -> int:
    try:
        return max(0, int(round(float(str(v).replace(",", "")))))
    except (TypeError, ValueError):
        return 0


# ---- WooCommerce ----
async def fetch_woocommerce(client, base: str, c: dict) -> list[dict]:
    out, page = [], 1
    while len(out) < MAX_PRODUCTS:
        r = await fetch(client, f"{base}/wp-json/wc/v3/products", auth=(c["key"], c["secret"]), https_only=True,
                        params={"per_page": 100, "page": page, "status": "publish"})
        if r.status_code in (401, 403):
            try:  # sites often block the whole REST API with a security plugin; say so instead of blaming the key
                why = f" Máy chủ báo: {r.json().get('message') or r.json().get('code')}."
            except Exception:
                why = ""
            raise ValueError("WooCommerce từ chối khóa API (kiểm tra key/secret, quyền Read; nếu site dùng plugin bảo mật "
                             "chặn REST API thì cần cho phép /wp-json/wc/ )." + why)
        r.raise_for_status()
        batch = r.json()
        for p in batch:
            stock = p.get("stock_quantity")
            if stock is None:  # stock not managed per product: only in/out is known
                stock = -1 if p.get("stock_status") in ("instock", "onbackorder") else 0
            out.append(dict(sku=(p.get("sku") or f"WC{p['id']}"), name=p.get("name", ""),
                            category=(p.get("categories") or [{}])[0].get("name", ""),
                            price=_price(p.get("price") or p.get("regular_price")), stock=max(stock, -1),
                            description=_clean(p.get("short_description") or p.get("description")),
                            url=p.get("permalink", ""), image=((p.get("images") or [{}])[0].get("src") or "")))
        if len(batch) < 100:
            break
        page += 1
    return out


# ---- Haravan / Sapo / Shopify share the "products with variants" shape ----
def _variants(products: list[dict], site: str) -> list[dict]:
    out = []
    for p in products:
        vs = p.get("variants") or []
        for v in vs:
            title = (v.get("title") or "").strip()
            name = p.get("title", "") if len(vs) == 1 or title in ("", "Default Title") else f"{p.get('title', '')} ({title})"
            qty = v.get("inventory_quantity")
            tracked = v.get("inventory_management") not in (None, "")
            stock = max(int(qty), 0) if tracked and qty is not None else -1
            out.append(dict(sku=(v.get("sku") or f"{p['id']}-{v['id']}"), name=name, category=p.get("product_type") or "",
                            price=_price(v.get("price")), stock=stock, description=_clean(p.get("body_html")),
                            url=f"{site}/products/{p['handle']}" if p.get("handle") else site,
                            image=((p.get("image") or {}).get("src") or (p.get("images") or [{}])[0].get("src") or "")))
    return out


async def _paged(client, url, *, headers=None, auth=None, https_only=True) -> list[dict]:
    items, page = [], 1
    while len(items) < MAX_PRODUCTS:
        r = await fetch(client, url, headers=headers, auth=auth, https_only=https_only, params={"limit": 250, "page": page})
        if r.status_code in (401, 403):
            raise ValueError("Nền tảng từ chối thông tin API (kiểm tra token/key và quyền đọc sản phẩm, tồn kho)")
        r.raise_for_status()
        batch = r.json().get("products", [])
        items += batch
        if len(batch) < 250:
            break
        page += 1
    return items


async def fetch_haravan(client, base: str, c: dict) -> list[dict]:
    return _variants(await _paged(client, "https://apis.haravan.com/com/products.json", headers={"Authorization": f"Bearer {c['token']}"}), base)


async def fetch_sapo(client, base: str, c: dict) -> list[dict]:
    return _variants(await _paged(client, f"{base}/admin/products.json", auth=(c["key"], c["secret"])), base)


async def fetch_shopify(client, base: str, c: dict) -> list[dict]:
    items, url, params = [], f"{base}/admin/api/2024-10/products.json", {"limit": 250}
    while url and len(items) < MAX_PRODUCTS:
        r = await fetch(client, url, headers={"X-Shopify-Access-Token": c["token"]}, params=params, https_only=True)
        if r.status_code in (401, 403):
            raise ValueError("Shopify từ chối token (kiểm tra quyền read_products, read_inventory)")
        r.raise_for_status()
        items += r.json().get("products", [])
        m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("link", ""))
        url, params = (m.group(1), None) if m else (None, None)
    return _variants(items, base)


FETCHERS = {"woocommerce": fetch_woocommerce, "haravan": fetch_haravan, "sapo": fetch_sapo, "shopify": fetch_shopify}


def normalize_base(url: str) -> str:
    u = urlparse(url.strip() if "://" in url else "https://" + url.strip())
    base = f"https://{u.netloc}"
    assert_public_url(base, https_only=True)
    return base


async def sync(shop: str, client: httpx.AsyncClient | None = None) -> int:
    """Pull the catalog and replace the shop's products. Records the outcome on the connector row."""
    async with async_session_maker() as s:
        row = await s.get(ShopConnector, shop)
        if not row:
            raise KeyError(shop)
        own = client is None
        client = client or httpx.AsyncClient()
        try:
            items = await FETCHERS[row.platform](client, row.base_url, decrypt(row.secret_enc))
            if not items:
                raise ValueError("Nền tảng trả về 0 sản phẩm; giữ nguyên danh sách cũ")
            n = await replace_products(shop, items)
            row.last_status, row.last_count = "ok", n
        except Exception as e:
            row.last_status = f"lỗi: {str(e)[:250]}"
            n = -1
        finally:
            if own:
                await client.aclose()
        row.last_sync = row.edit_time = datetime.now()
        await s.commit()
    if n >= 0:
        await scan_prices(shop)
    return n
