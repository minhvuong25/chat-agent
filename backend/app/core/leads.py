"""Capture phone numbers customers type into the chat as call-back leads (one per phone per shop)."""
import re
from datetime import datetime
from uuid import uuid4

from sqlalchemy import select

from core.notify import notify_staff
from core.pii import _PHONE_LOOSE, mask_pii
from db.database import async_session_maker
from db.models.lead import Lead


def phones_in(text: str) -> list[str]:
    """Vietnamese mobile/landline-style numbers typed in any common format, normalized to 0xxxxxxxxx, de-duplicated."""
    out = []
    for m in _PHONE_LOOSE.finditer(text or ""):
        d = re.sub(r"\D", "", m.group(0))
        d = "0" + d[2:] if d.startswith("84") else d
        if d not in out:
            out.append(d)
    return out


async def capture(shop: str, customer_id: int, name: str, thread_key: str, question: str) -> int:
    """Store new phones found in a customer message. Returns how many new leads were created."""
    found = phones_in(question)
    if not found:
        return 0
    new = []
    async with async_session_maker() as s:
        have = {r for r in (await s.execute(select(Lead.phone).where(Lead.shop_id == shop, Lead.phone.in_(found)))).scalars()}
        now = datetime.now()
        for ph in found:
            if ph not in have:
                new.append(Lead(id=str(uuid4()), shop_id=shop, customer_id=customer_id, thread_key=thread_key, phone=ph,
                                name=(name or "")[:100], context=mask_pii(question, loose=True)[:300], create_time=now, edit_time=now))
        s.add_all(new)
        await s.commit()
    for lead in new:
        await notify_staff(f"[{shop}] Khách để lại SĐT {lead.phone}" + (f" ({lead.name})" if lead.name else "") + f": {lead.context[:120]}", shop)
    return len(new)
