"""Per-shop settings, allowed websites, and daily usage / quota.

ponytail: usage is counted in SQLite with one UPDATE per message; under heavy concurrency the daily limit can be
exceeded by a few messages. Move the counter to Redis if you run several workers.
"""
import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from db.database import async_session_maker
from db.models.tenancy import ShopConfig, ShopUsage

# These values end up in an HTTP header (CSP frame-ancestors): accept nothing but a plain origin.
ORIGIN_RE = re.compile(r"^https?://(\*\.)?[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass
class Config:
    suggestions: list[str] = field(default_factory=list)
    contacts: list[dict] = field(default_factory=list)  # [{"label", "value", "url"}]
    domains: list[str] = field(default_factory=list)
    bot_name: str = ""
    color: str = ""
    greeting: str = ""
    persona: str = ""
    daily_limit: int = 0
    active: bool = True


_cache: dict[str, tuple[float, Config]] = {}


def invalidate(shop: str) -> None:
    _cache.pop(shop, None)


def parse_suggestions(text: str) -> list[str]:
    lines = [" ".join(l.split()) for l in (text or "").splitlines() if l.strip()]
    if len(lines) > 4 or any(len(l) > 100 for l in lines):
        raise ValueError("Tối đa 4 câu gợi ý, mỗi câu không quá 100 ký tự")
    return lines


def parse_contacts(text: str) -> list[dict]:
    """'Tư vấn Zalo | 0886060660 | https://zalo.me/0886060660' per line; no link + a phone-like value -> tel: link."""
    out = []
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split("|")]
        label, value, url = (parts + ["", ""])[:3]
        if not label or not value or len(parts) > 3 or len(label) > 40 or len(value) > 60:
            raise ValueError("Mỗi dòng liên hệ có dạng: Tên | Số hoặc nội dung | Liên kết (không bắt buộc)")
        digits = re.sub(r"\D", "", value)
        if not url and len(digits) >= 8 and re.fullmatch(r"[\d\s.+()-]+", value):
            url = "tel:" + digits
        if url and not re.fullmatch(r"(https?://|tel:|mailto:)\S{1,300}", url):
            raise ValueError("Liên kết phải bắt đầu bằng https://, http://, tel: hoặc mailto:")
        out.append({"label": label, "value": value, "url": url})
    if len(out) > 4:
        raise ValueError("Tối đa 4 dòng liên hệ")
    return out


def contacts_text(items: list[dict], plain: bool = False) -> str:
    """Back to the one-line-per-contact text. plain=True hides the automatic tel: link (what the owner originally typed)."""
    return "\n".join(f"{c['label']} | {c['value']}" if plain and c["url"].startswith("tel:") else f"{c['label']} | {c['value']} | {c['url']}" for c in items)


def parse_origins(text: str) -> list[str]:
    """'https://A.com/ http://b.test' -> ['https://a.com', 'http://b.test']; raises ValueError on anything else."""
    out = []
    for raw in re.split(r"[\s,]+", text or ""):
        o = raw.strip().rstrip("/").lower()
        if not o:
            continue
        if not ORIGIN_RE.match(o):
            raise ValueError(f"Địa chỉ website không hợp lệ: {raw[:60]} (dạng đúng: https://tenmien.vn)")
        if o not in out:
            out.append(o)
    return out


async def get_config(shop: str) -> Config:
    """Cached 30 s; an edit shows up within half a minute even without invalidate()."""
    hit = _cache.get(shop)
    if hit and time.monotonic() - hit[0] < 30:
        return hit[1]
    async with async_session_maker() as s:
        row = await s.get(ShopConfig, shop)
    cfg = Config() if not row else Config(suggestions=parse_suggestions(row.suggestions), contacts=parse_contacts(row.contacts),
                                         domains=[d for d in row.domains.split() if d], bot_name=row.bot_name, color=row.color,
                                         greeting=row.greeting, persona=row.persona, daily_limit=row.daily_limit, active=bool(row.active))
    if len(_cache) > 1000:
        _cache.clear()
    _cache[shop] = (time.monotonic(), cfg)
    return cfg


async def save_config(shop: str, **fields) -> Config:
    """Validate and upsert the given fields (others keep their value). Raises ValueError with a Vietnamese message."""
    clean: dict = {}
    for k, v in fields.items():
        if v is None:
            continue
        if k == "domains":
            clean[k] = "\n".join(parse_origins(v if isinstance(v, str) else " ".join(v)))
        elif k == "color":
            if v and not COLOR_RE.match(v):
                raise ValueError("Màu phải có dạng #RRGGBB, ví dụ #F5821F")
            clean[k] = v
        elif k in ("bot_name", "greeting", "persona"):
            limit = {"bot_name": 60, "greeting": 200, "persona": 1500}[k]
            clean[k] = " ".join(v.split()) if k != "persona" else v.strip()
            if len(clean[k]) > limit:
                raise ValueError(f"{k} dài quá {limit} ký tự")
        elif k == "suggestions":
            clean[k] = "\n".join(parse_suggestions(v))
        elif k == "contacts":
            clean[k] = contacts_text(parse_contacts(v))
        elif k == "daily_limit":
            if not 0 <= int(v) <= 10_000_000:
                raise ValueError("Hạn mức ngày phải từ 0 trở lên (0 = không giới hạn)")
            clean[k] = int(v)
        elif k == "active":
            clean[k] = 1 if v else 0
    async with async_session_maker() as s:
        row = await s.get(ShopConfig, shop) or ShopConfig(shop_id=shop)
        for k, v in clean.items():
            setattr(row, k, v)
        s.add(row)
        await s.commit()
    invalidate(shop)
    return await get_config(shop)


async def _bump(shop: str, messages: int = 0, tokens: int = 0) -> None:
    day = date.today().isoformat()
    key = f"{shop}:{day}"
    async with async_session_maker() as s:
        for _ in range(2):  # the second round only happens if two requests created today's row at the same moment
            r = await s.execute(update(ShopUsage).where(ShopUsage.id == key)
                                .values(messages=ShopUsage.messages + messages, tokens=ShopUsage.tokens + tokens))
            if r.rowcount:
                break
            try:
                s.add(ShopUsage(id=key, shop_id=shop, day=day, messages=messages, tokens=tokens))
                await s.flush()
                break
            except IntegrityError:
                await s.rollback()
        await s.commit()


async def gate(shop: str) -> None:
    """Call before answering: refuses if the shop is switched off or out of messages today, else counts one message."""
    c = await get_config(shop)
    if not c.active:
        raise HTTPException(429, "Trợ lý của shop đang tạm ngưng. Vui lòng liên hệ trực tiếp với shop.")
    if c.daily_limit:
        async with async_session_maker() as s:
            row = await s.get(ShopUsage, f"{shop}:{date.today().isoformat()}")
        if row and row.messages >= c.daily_limit:
            raise HTTPException(429, "Trợ lý đã hết lượt trả lời hôm nay. Vui lòng quay lại vào ngày mai hoặc liên hệ trực tiếp với shop.")
    await _bump(shop, messages=1)


async def add_tokens(shop: str, n: int) -> None:
    if n > 0:
        await _bump(shop, tokens=n)


async def usage(days: int = 30) -> dict[str, dict]:
    """{shop: {today_messages, messages, tokens}} over the last `days` days (today included)."""
    today = date.today().isoformat()
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    async with async_session_maker() as s:
        rows = (await s.execute(select(ShopUsage.shop_id, ShopUsage.day, func.sum(ShopUsage.messages), func.sum(ShopUsage.tokens))
                                .where(ShopUsage.day >= since).group_by(ShopUsage.shop_id, ShopUsage.day))).all()
    out: dict[str, dict] = {}
    for shop, day, m, t in rows:
        u = out.setdefault(shop, {"today_messages": 0, "messages": 0, "tokens": 0})
        u["messages"] += int(m or 0)
        u["tokens"] += int(t or 0)
        if day == today:
            u["today_messages"] = int(m or 0)
    return out
