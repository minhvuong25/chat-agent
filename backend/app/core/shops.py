"""Tenants. Shop 'default' comes from .env; others live in the shop table (create with ../create_shop.py)."""
import hashlib, hmac, re, secrets, time
from dataclasses import dataclass

from core.config import settings
from db.database import async_session_maker
from db.models.shop import Shop

DEFAULT = "default"
SUPER = "_super"  # not a real shop: KEY_RE forbids a leading underscore, so no tenant can be called this
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}$")  # also used as a folder name: no dots or slashes


@dataclass
class ShopInfo:
    key: str
    name: str
    secret: str
    admin_hash: str


def hash_password(pw: str) -> str:
    salt = secrets.token_hex(8)
    return f"{salt}${hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()}"


def check_password(pw: str, stored: str) -> bool:
    try:
        salt, h = stored.split("$")
        return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex(), h)
    except Exception:
        return False


_cache: dict[str, tuple[float, ShopInfo | None]] = {}


async def get_shop(key: str) -> ShopInfo | None:
    """Look a shop up (cached 60 s; an edit to a shop row shows up within a minute)."""
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < 60:
        return hit[1]
    info = None
    if key == SUPER:
        # operator tokens get their own signing key, derived from the operator password: no shop's secret can forge one
        if settings.SUPER_ADMIN_PASSWORD:
            info = ShopInfo(SUPER, "Operator", hashlib.sha256(f"super|{settings.CHAT_JWT_SECRET}|{settings.SUPER_ADMIN_PASSWORD}".encode()).hexdigest(), "")
    elif key == DEFAULT:
        if settings.CHAT_JWT_SECRET:
            info = ShopInfo(DEFAULT, settings.SHOP_NAME, settings.CHAT_JWT_SECRET,
                            hash_password(settings.ADMIN_PASSWORD) if settings.ADMIN_PASSWORD else "")
    elif KEY_RE.match(key):
        async with async_session_maker() as s:
            row = await s.get(Shop, key)
        info = ShopInfo(row.key, row.name, row.secret, row.admin_hash) if row else None
    if len(_cache) > 1000:
        _cache.clear()
    _cache[key] = (time.monotonic(), info)
    return info
