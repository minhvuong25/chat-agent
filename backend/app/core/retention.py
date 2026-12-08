import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import delete

from core.config import settings
from db.database import async_session_maker
from db.models.chat_log import ChatLog
from db.models.handoff import Handoff
from db.models.lead import Lead

logger = logging.getLogger(__name__)


async def purge_old(days: int) -> tuple[int, int]:
    """Delete chat logs and finished hand-offs older than `days`. Returns (logs, handoffs) deleted."""
    cutoff = datetime.now() - timedelta(days=days)
    async with async_session_maker() as s:
        a = (await s.execute(delete(ChatLog).where(ChatLog.create_time < cutoff))).rowcount
        b = (await s.execute(delete(Handoff).where(Handoff.create_time < cutoff, Handoff.status == "done"))).rowcount
        await s.execute(delete(Lead).where(Lead.create_time < cutoff))  # contact details are not kept forever either
        await s.commit()
    return a or 0, b or 0


async def retention_loop() -> None:
    """Run once at startup and then daily. LOG_RETENTION_DAYS=0 disables it."""
    while settings.LOG_RETENTION_DAYS > 0:
        try:
            logs, handoffs = await purge_old(settings.LOG_RETENTION_DAYS)
            if logs or handoffs:
                logger.info("retention: deleted %s chat logs and %s hand-offs", logs, handoffs)
        except Exception:
            logger.exception("retention purge failed")
        await asyncio.sleep(24 * 3600)
