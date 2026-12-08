import logging
from datetime import datetime

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.leads import capture as capture_lead
from core.pii import mask_pii
from db.database import async_session_maker
from db.models.chat_log import ChatLog

logger = logging.getLogger(__name__)


def tools_since_last_human(messages) -> list[str]:
    """tool names called while answering the latest question"""
    start = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1) + 1
    return sorted({c["name"] for m in messages[start:] if isinstance(m, AIMessage) for c in (m.tool_calls or [])})


# tool outputs that mean "the shop has no answer for this" (a knowledge gap worth reviewing)
MISS_MARKERS = ("no matching product", "no policy found", "product not found")


def is_miss(message) -> bool:
    return isinstance(message, ToolMessage) and any(m in str(message.content) for m in MISS_MARKERS)


def miss_since_last_human(messages) -> bool:
    start = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1) + 1
    return any(is_miss(m) for m in messages[start:])


async def save_log(**fields) -> None:
    """Never let logging break a chat: swallow and report errors."""
    try:
        now = datetime.now()
        for k in ("question", "answer"):
            fields[k] = (fields.get(k) or "")[: 4000 if k == "question" else 20000]
        try:  # a phone number typed by the customer becomes a call-back lead; never at the cost of the log itself
            await capture_lead(fields.get("shop_id", "default"), fields.get("customer_id", 0), fields.get("customer_name", ""),
                               fields.get("thread_key", ""), fields["question"])
        except Exception:
            logger.exception("could not capture lead")
        fields["question"] = mask_pii(fields["question"], loose=True)
        fields["answer"] = mask_pii(fields["answer"], loose=False)
        fields["tools"] = ",".join(fields.get("tools") or [])
        async with async_session_maker() as s:
            s.add(ChatLog(**fields, create_time=now, edit_time=now))
            await s.commit()
    except Exception:
        logger.exception("could not save chat log")
