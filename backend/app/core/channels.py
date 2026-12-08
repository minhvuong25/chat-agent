"""Per-shop Messenger / Zalo OA credentials (encrypted at rest) and Zalo token refresh.

The shop 'default' falls back to the FB_* / ZALO_* values in .env when it has no saved credentials, so single-shop
installs keep working. Zalo rotates the refresh token on every refresh, so refreshes are serialized per shop.
"""
import asyncio
import time
from datetime import datetime, timedelta

import httpx

from core.config import settings
from core.notify import notify_staff
from core.connectors import decrypt, encrypt
from db.database import async_session_maker
from db.models.integrations import ShopChannel

FIELDS = {  # required, optional
    "messenger": (("app_secret", "page_token", "verify_token"), ()),
    "zalo": (("app_id", "oa_secret", "access_token"), ("refresh_token",)),
}
ZALO_REFRESH_URL = "https://oauth.zaloapp.com/v4/oa/access_token"
_locks: dict[str, asyncio.Lock] = {}
_alerted: dict[str, float] = {}


def http() -> httpx.AsyncClient:  # one place to swap the client (tests)
    return httpx.AsyncClient(timeout=15)


def _env(channel: str) -> dict | None:
    s = settings
    c = ({"app_secret": s.FB_APP_SECRET, "page_token": s.FB_PAGE_TOKEN, "verify_token": s.FB_VERIFY_TOKEN} if channel == "messenger"
         else {"app_id": s.ZALO_APP_ID, "oa_secret": s.ZALO_OA_SECRET, "access_token": s.ZALO_OA_ACCESS_TOKEN})
    return c if all(c.values()) else None


async def get_creds(shop: str, channel: str) -> dict | None:
    async with async_session_maker() as s:
        row = await s.get(ShopChannel, (shop, channel))
    if row and row.secret_enc:
        return decrypt(row.secret_enc)
    return _env(channel) if shop == "default" else None


async def save_creds(shop: str, channel: str, creds: dict, expires: datetime | None = None) -> None:
    async with async_session_maker() as s:
        row = await s.get(ShopChannel, (shop, channel)) or ShopChannel(shop_id=shop, channel=channel)
        row.secret_enc, row.token_expires, row.last_error, row.edit_time = encrypt(creds), expires, "", datetime.now()
        s.add(row)
        await s.commit()


async def note_error(shop: str, channel: str, msg: str) -> None:
    async with async_session_maker() as s:
        row = await s.get(ShopChannel, (shop, channel))
        if row:
            row.last_error = msg[:300]
            await s.commit()


async def refresh_zalo(shop: str) -> bool:
    """Exchange the refresh token for a new access token. True on success."""
    async with _locks.setdefault(shop, asyncio.Lock()):
        c = await get_creds(shop, "zalo")
        if not c or not c.get("refresh_token"):
            return False
        try:
            async with http() as cl:
                r = await cl.post(ZALO_REFRESH_URL, headers={"secret_key": c["oa_secret"]},
                                  data={"refresh_token": c["refresh_token"], "app_id": c["app_id"], "grant_type": "refresh_token"})
            d = r.json()
            if not d.get("access_token"):
                raise ValueError(d.get("error_description") or d.get("error_name") or "refresh failed")
            c.update(access_token=d["access_token"], refresh_token=d.get("refresh_token") or c["refresh_token"])
            await save_creds(shop, "zalo", c, datetime.now() + timedelta(seconds=int(d.get("expires_in") or 90000)))
            return True
        except Exception as e:
            await note_error(shop, "zalo", f"không làm mới được token Zalo: {e}")
            if time.monotonic() - _alerted.get(shop, -1e9) > 24 * 3600:  # at most one alert a day per shop
                _alerted[shop] = time.monotonic()
                await notify_staff(f"[{shop}] Zalo OA: không làm mới được token ({str(e)[:120]}). Bot Zalo sẽ ngừng trả lời; vào Admin > Tài liệu & sản phẩm > Kênh chat để nhập token mới.", shop)
            return False


async def refresh_due_zalo(within_hours: int = 3) -> None:
    """Scheduler hook: refresh tokens that expire soon (access tokens live ~25 h)."""
    from sqlalchemy import select
    async with async_session_maker() as s:
        due = [r.shop_id for r in (await s.execute(select(ShopChannel).where(ShopChannel.channel == "zalo"))).scalars().all()
               if r.token_expires and r.token_expires < datetime.now() + timedelta(hours=within_hours)]
    for shop in due:
        await refresh_zalo(shop)
