"""Push a staff alert (hand-off request, new phone number, ...). Telegram and/or a generic webhook (Slack/Discord/n8n).

Each shop can set its own destination (stored encrypted, see save_dest); a shop without one falls back to the operator's
channel from .env, so no alert is lost. Best effort: never raises, so a dead notifier cannot break the chat.
"""
import logging
import re

import httpx

from core.config import settings
from core.netsafe import assert_public_url
from db.database import async_session_maker
from db.models.tenancy import ShopNotify

log = logging.getLogger(__name__)

TG_TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$")
TG_CHAT_RE = re.compile(r"^(-?\d{4,}|@[A-Za-z0-9_]{4,})$")


async def get_dest(shop: str) -> dict:
    """The shop's own destination: {tg_token, tg_chat, webhook} (only the keys that are set)."""
    from core.connectors import decrypt  # lazy: connectors -> clarify -> notify would be a circular import
    async with async_session_maker() as s:
        row = await s.get(ShopNotify, shop)
    return decrypt(row.secret_enc) if row and row.secret_enc else {}


async def save_dest(shop: str, tg_token: str | None = None, tg_chat: str | None = None, webhook: str | None = None) -> None:
    """None keeps the current value, "" clears it. Raises ValueError with a Vietnamese message on bad input."""
    from core.connectors import encrypt
    cur = await get_dest(shop)
    new = {"tg_token": tg_token, "tg_chat": tg_chat, "webhook": webhook}
    for k, v in new.items():
        if v is None:
            continue
        v = v.strip()
        if v and k == "tg_token" and not TG_TOKEN_RE.match(v):
            raise ValueError("Mã bot Telegram không đúng dạng (ví dụ 123456789:AAE...). Lấy từ @BotFather.")
        if v and k == "tg_chat" and not TG_CHAT_RE.match(v):
            raise ValueError("Chat ID Telegram là một dãy số (nhóm thì bắt đầu bằng dấu -), hoặc @tenkenh.")
        if v and k == "webhook":
            assert_public_url(v, https_only=True)  # typed by the shop owner: public https hosts only (no SSRF)
        if v:
            cur[k] = v
        else:
            cur.pop(k, None)
    if bool(cur.get("tg_token")) != bool(cur.get("tg_chat")):
        raise ValueError("Telegram cần nhập cả mã bot và chat ID, hoặc để trống cả hai.")
    async with async_session_maker() as s:
        row = await s.get(ShopNotify, shop) or ShopNotify(shop_id=shop)
        row.secret_enc, row.last_error = (encrypt(cur) if cur else ""), ""
        s.add(row)
        await s.commit()


async def _record_error(shop: str, msg: str) -> None:
    async with async_session_maker() as s:
        row = await s.get(ShopNotify, shop)
        if row:
            row.last_error = msg[:300]
            await s.commit()


async def _deliver(dest: dict, text: str, own: bool) -> str:
    """Send to one destination. Returns "" on success, else a short reason. `own` = typed by a shop owner (re-checked)."""
    errs = []
    async with httpx.AsyncClient(timeout=8) as c:
        if dest.get("tg_token") and dest.get("tg_chat"):
            try:
                r = await c.post(f"https://api.telegram.org/bot{dest['tg_token']}/sendMessage", json={"chat_id": dest["tg_chat"], "text": text})
                if not r.json().get("ok"):
                    errs.append("Telegram: " + str(r.json().get("description", r.status_code))[:120])
            except Exception as e:
                errs.append(f"Telegram: {type(e).__name__}")
        if dest.get("webhook"):
            try:
                if own:
                    assert_public_url(dest["webhook"], https_only=True)
                r = await c.post(dest["webhook"], json={"text": text, "content": text})  # "text" = Slack/n8n, "content" = Discord
                if r.status_code >= 300:
                    errs.append(f"Webhook: HTTP {r.status_code}")
            except Exception as e:
                errs.append(f"Webhook: {str(e)[:100] if isinstance(e, ValueError) else type(e).__name__}")
    return "; ".join(errs)


async def notify_staff(text: str, shop: str | None = None) -> None:
    """Alert the shop's own destination if it has one, else the operator's (.env). No shop = operator-level alert."""
    try:
        own = await get_dest(shop) if shop else {}
        if own:
            err = await _deliver(own, text, own=True)
            await _record_error(shop, err)
            if err:
                log.warning("notify_staff(%s) failed: %s", shop, err)
            return
        env = {"tg_token": settings.TELEGRAM_BOT_TOKEN, "tg_chat": settings.TELEGRAM_CHAT_ID, "webhook": settings.HANDOFF_WEBHOOK_URL}
        env = {k: v for k, v in env.items() if v}
        if env:
            await _deliver(env, text, own=False)
    except Exception as e:
        log.warning("notify_staff failed: %s", e)


async def send_test(shop: str) -> str:
    """For the 'send a test' button: returns "" if delivered, else why not."""
    own = await get_dest(shop)
    if not own:
        return "Chưa cài kênh nhận thông báo nào."
    err = await _deliver(own, "Tin nhắn thử từ trợ lý AI: kênh này đã nhận được thông báo.", own=True)
    await _record_error(shop, err)
    return err
