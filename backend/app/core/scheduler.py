"""Background refresh: platform connectors and web sources. One failing shop never stops the others."""
import asyncio
import logging

from sqlalchemy import select

from core import channels, connectors, webcrawl
from core.config import settings
from db.database import async_session_maker
from db.models.integrations import ShopConnector

log = logging.getLogger(__name__)
TICK = 300  # seconds between checks; each job still honours its own interval


async def sync_loop() -> None:
    last_web = 0.0
    last_conn = 0.0
    loop = asyncio.get_running_loop()
    while True:
        await asyncio.sleep(TICK)
        now = loop.time()
        try:
            await channels.refresh_due_zalo()  # cheap: one small query; only calls Zalo when a token expires within 3 h
            if settings.CONNECTOR_SYNC_MINUTES > 0 and now - last_conn >= settings.CONNECTOR_SYNC_MINUTES * 60:
                last_conn = now
                async with async_session_maker() as s:
                    shops = [r.shop_id for r in (await s.execute(select(ShopConnector))).scalars().all()]
                for shop in shops:
                    await connectors.sync(shop)
            if settings.WEB_REFRESH_HOURS > 0 and now - last_web >= 3600:  # hourly check; refresh() skips fresh sources
                last_web = now
                await webcrawl.refresh_all(settings.WEB_REFRESH_HOURS)
        except Exception:
            log.exception("background sync failed")
