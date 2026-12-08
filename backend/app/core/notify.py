"""Push a staff alert (e.g. handoff request). Telegram and/or a generic webhook (Slack/Discord/n8n).
Best effort: never raises, so a dead notifier cannot break the chat."""
import logging

import httpx

from core.config import settings

log = logging.getLogger(__name__)


async def notify_staff(text: str) -> None:
    try:
        async with httpx.AsyncClient(timeout=8) as c:
            if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
                await c.post(f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
                             json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": text})
            if settings.HANDOFF_WEBHOOK_URL:  # "text" = Slack/n8n, "content" = Discord
                await c.post(settings.HANDOFF_WEBHOOK_URL, json={"text": text, "content": text})
    except Exception as e:
        log.warning("notify_staff failed: %s", e)
