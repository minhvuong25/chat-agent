import logging
import re
import unicodedata
from core.config import settings
from fastapi import APIRouter, BackgroundTasks, Depends, status
from core import tenancy
from core.notify import notify_staff
from core.auth import current_user, thread_key
from core.ratelimit import per_user
from fastapi.exceptions import HTTPException
from fastapi.responses import StreamingResponse

from uuid import UUID, uuid4
from langchain_core.messages import AIMessage, AIMessageChunk, AnyMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, Interrupt
from api.schema.chatSchema import UserInput, ChatMessage, StreamInput
from asyncio import CancelledError
from ai.agent.agents import get_agent, DEFAULT_AGENT, CompiledStateGraph
from typing import Any, Union, Dict, List, Optional
from utils.chat_utils import langchain_to_chat_message, remove_tool_calls, convert_message_content_to_string
from collections.abc import AsyncGenerator
import json
import time
from datetime import datetime
from pydantic import BaseModel, Field
from core.chat_log import is_miss, miss_since_last_human, save_log, tools_since_last_human
from db.models.handoff import Handoff
from db.database import async_session_maker
from db.models.chat_log import ChatLog

logger = logging.getLogger(__name__)

# tool results that the UI shows as cards (product / order) instead of raw data
CARD_TOOLS = {"search_products": "products", "get_product": "products", "get_my_orders": "orders", "track_order": "orders"}


def _cards_event(message) -> dict | None:
    if not isinstance(message, ToolMessage) or message.name not in CARD_TOOLS:
        return None
    try:
        data = json.loads(message.content)
    except Exception:
        return None
    items = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    items = [i for i in items if isinstance(i, dict) and ("sku" in i or "code" in i)][:6]
    for i in items:
        i.pop("shipping_address", None)  # not needed on the card
    return {"type": "cards", "kind": CARD_TOOLS[message.name], "items": items} if items else None


FOLLOWUPS = {  # tool used -> next questions a customer usually asks
    "search_products": ["Sản phẩm này còn hàng không?", "Phí ship và thời gian giao hàng?", "Gợi ý sản phẩm tương tự"],
    "get_product": ["Sản phẩm này còn hàng không?", "Phí ship và thời gian giao hàng?", "Gợi ý sản phẩm tương tự"],
    "search_policy": ["Chính sách đổi trả và bảo hành?", "Phí ship và thời gian giao hàng?", "Liên hệ tư vấn như thế nào?"],
    "get_my_orders": ["Tôi muốn đổi trả đơn này", "Liên hệ nhân viên hỗ trợ"],
    "track_order": ["Tôi muốn đổi trả đơn này", "Liên hệ nhân viên hỗ trợ"],
}


def _words(s: str) -> set[str]:
    return set(re.findall(r"\w+", unicodedata.normalize("NFD", s.lower().replace("đ", "d")).encode("ascii", "ignore").decode()))


def _dup(q: str, asked: str) -> bool:
    """Chip repeats the question just asked: more than half of its words (accents ignored) are already in it."""
    w = _words(q)
    return len(w & _words(asked)) * 2 > len(w)


def _followups(tools, asked: str, miss: bool) -> list[str]:
    """Free follow-up chips from the tools the answer used (no extra LLM call).
    ponytail: rule table; per-answer LLM-written suggestions if these feel too generic."""
    if miss:
        return ["Liên hệ nhân viên hỗ trợ"]
    out = []
    for t in sorted(tools):
        out += [q for q in FOLLOWUPS.get(t, []) if q not in out and not _dup(q, asked)]
    return out[:3]


def _sources_event(message) -> dict | None:
    """Where a knowledge answer came from: shown under the reply so the customer can check it."""
    if not isinstance(message, ToolMessage) or message.name != "search_policy":
        return None
    try:
        hits = json.loads(message.content)
    except Exception:
        return None
    seen, items = set(), []
    for h in hits if isinstance(hits, list) else []:
        if not isinstance(h, dict) or not h.get("source") or h.get("relevance", 1) < 0.6:
            continue
        url = h.get("url") if str(h.get("url", "")).startswith(("http://", "https://")) else ""
        if (h["source"], url) not in seen:
            seen.add((h["source"], url))
            items.append({"source": h["source"], "url": url})
    return {"type": "sources", "items": items[:3]} if items else None


async def _shop_gate(user: dict = Depends(current_user)):
    """Last dependency on purpose: a message refused by the rate limit above is not counted against the shop's quota."""
    await tenancy.gate(user["shop"])


chat_router = APIRouter(prefix="/chat", tags=["chat"],)

@chat_router.post("/invoke", dependencies=[Depends(per_user("chat", settings.CHAT_RATE_PER_MIN, 60)), Depends(per_user("chat-day", settings.CHAT_DAILY_LIMIT, 86400)), Depends(_shop_gate)])
async def invoke(user_input: UserInput, user: dict = Depends(current_user)) -> ChatMessage:
    """
    Use user input to invoke a proxy to get the final response.

    If no agent_id is provided, the default proxy will be used.
    Use thread_id to persist and continue multi-turn dialogues. The run_id keyword argument will also be attached to the message for recording feedback.
    """
    agent: CompiledStateGraph = get_agent(user_input.agent_id)
    
    kwargs, run_id = await _handle_input(user_input, agent, user)
    t0, answer, tools, err, miss = time.time(), "", [], "", False
    try:
        response_events = await agent.ainvoke(**kwargs, stream_mode=["updates", "values"])
        response_type, response = response_events[-1]
        if response_type == "values":
            # Normal response, the agent completed successfully
            output = langchain_to_chat_message(response["messages"][-1])
        elif response_type == "updates" and "__interrupt__" in response:
            # The last thing to occur was an interrupt
            # Return the value of the first interrupt as an AIMessage
            output = langchain_to_chat_message(
                AIMessage(content=response["__interrupt__"][0].value)
            )
        else:
            raise ValueError(f"Unexpected response type: {response_type}")

        output.run_id = str(run_id)
        answer = output.content if isinstance(output.content, str) else str(output.content)
        if response_type == "values":
            tools = tools_since_last_human(response["messages"])
            miss = miss_since_last_human(response["messages"])
        return output
    except Exception as e:
        err = str(e)[:500]
        logger.error(f"An exception occurred: {e}")
        raise HTTPException(status_code=500, detail="Unexpected error")
    finally:
        await save_log(run_id=str(run_id), shop_id=user["shop"], thread_key=kwargs["config"]["configurable"]["thread_id"],
                       customer_id=user["sub"], customer_name=user.get("name", ""), agent_id=user_input.agent_id or "",
                       model=settings.DEFAULT_MODEL or "", question=user_input.message, answer=answer, tools=tools,
                       latency_ms=int((time.time() - t0) * 1000), error=err, miss=int(miss))
    
    
@chat_router.post("/stream", response_class=StreamingResponse, dependencies=[Depends(per_user("chat", settings.CHAT_RATE_PER_MIN, 60)), Depends(per_user("chat-day", settings.CHAT_DAILY_LIMIT, 86400)), Depends(_shop_gate)])
async def stream(user_input: StreamInput, user: dict = Depends(current_user)) -> StreamingResponse:
    """
    流式传输代理的响应。
    
    """

    return StreamingResponse(
        message_generator(user_input, user),
        media_type="text/event-stream",
    )


async def _handle_input(
    user_input: UserInput, agent: CompiledStateGraph, user: dict
) -> tuple[dict[str, Any], UUID]:
    """
    Parse user input and handle any required interrupt resumption.
    Returns kwargs for agent invocation and the run_id.
    """
    run_id = uuid4()
    thread_id = user_input.thread_id or str(uuid4())
    shop_cfg = await tenancy.get_config(user["shop"])

    # thread ids are namespaced per user so one user cannot read another's conversation
    configurable = {
        "thread_id": thread_key(user, thread_id),
        "shop": user["shop"],
        "shop_name": user["shop_name"],
        "model": settings.DEFAULT_MODEL,
        "user_id": user["sub"],
        "user_name": user.get("name", ""),
        "bot_name": shop_cfg.bot_name,
        "persona": shop_cfg.persona,
        # what the visitor is looking at; one line each, http(s) only (it is untrusted text, the prompt treats it as data)
        "page_title": " ".join((user_input.page_title or "").split())[:200],
        "page_text": " ".join((user_input.page_text or "").split())[:3000],
        "page_url": user_input.page_url if (user_input.page_url or "").startswith(("http://", "https://")) and " " not in user_input.page_url else "",
    }

    # Check whether agent_config exists in user_input
    if user_input.agent_config:
        # Find the intersection of the keys in the configurable dictionary and the keys in the user_input.agent_config dictionary
        overlap = configurable.keys() & user_input.agent_config.keys()
        if overlap:
            # If there is an intersection, it means that agent_config contains reserved keys, throw an HTTP exception
            raise HTTPException(
                status_code=422,
                detail=f"agent_config contains reserved keys: {overlap}",
            )
    # If there is no intersection, update the content of user_input.agent_config to the configurable dictionary
    configurable.update(user_input.agent_config)

    config = RunnableConfig(
        configurable=configurable,
        run_id=run_id,
    )

    # Check for interrupts that need to be resumed
    state = await agent.aget_state(config=config)
    interrupted_tasks = [
        task for task in state.tasks if hasattr(task, "interrupts") and task.interrupts
    ]

    if interrupted_tasks:
        # assume user input is response to resume agent execution from interrupt
        input = Command(resume=user_input.message)
    else:
        input = {"messages": [HumanMessage(content=user_input.message)]}

    kwargs = {
        "input": input,
        "config": config,
    }

    return kwargs, run_id

def _sse_response_example() -> dict[int, Any]:
    return {
        status.HTTP_200_OK: {
            "description": "Server Sent Event Response",
            "content": {
                "text/event-stream": {
                    "example": "data: {'type': 'token', 'content': 'Hello'}\n\ndata: {'type': 'token', 'content': ' World'}\n\ndata: end\n\n",
                    "schema": {"type": "string"},
                }
            },
        }
    }


async def message_generator(
    user_input: StreamInput,
    user: dict,
) -> AsyncGenerator[str, None]:
    """
    An asynchronous generator for generating messages, used for the responses of streaming agents.
    """
    agent: CompiledStateGraph = get_agent(user_input.agent_id)
    kwargs, run_id = await _handle_input(user_input, agent, user)
    t0, answer, token_text, tools, err, miss = time.time(), "", [], set(), "", False
    used = 0  # tokens the model reported for this turn (0 if the provider does not report usage)

    try:
        async for stream_event in agent.astream(
            **kwargs, stream_mode=["updates", "messages", "custom"]
        ):
            if not isinstance(stream_event, tuple):
                continue
            stream_mode, event = stream_event
            new_messages = []
            if stream_mode == "updates":
                for node, updates in event.items():
                    # A simple approach to handle agent interrupts.
                    if node == "__interrupt__":
                        interrupt: Interrupt
                        for interrupt in updates:
                            new_messages.append(AIMessage(content=interrupt.value))
                        continue
                    update_messages = updates.get("messages", [])
 
                     # Only retain the output of "supervisor"
                    if node == "supervisor":
                        if isinstance(update_messages[-1], AIMessage):
                            update_messages = [update_messages[-1]]
                        elif isinstance(update_messages[-1], ToolMessage):
                            if len(update_messages) > 1:
                                update_messages = [update_messages[-2],update_messages[-1]]
                            else:
                                update_messages = [update_messages[-1]]
                        else:
                            update_messages = []
                    if node in ("math_agent", "code_agent"):
                        update_messages = []
                    new_messages.extend(update_messages)

            if stream_mode == "custom":
                new_messages = [event]

            for message in new_messages:
                used += int((getattr(message, "usage_metadata", None) or {}).get("total_tokens", 0))
                if is_miss(message):
                    miss = True
                cards = _cards_event(message)
                if cards:
                    yield f"data: {json.dumps(cards)}\n\n"
                sources = _sources_event(message)
                if sources:
                    yield f"data: {json.dumps(sources)}\n\n"
                try:
                    chat_message = langchain_to_chat_message(message)
                    chat_message.run_id = str(run_id)
                except Exception as e:
                    logger.error(f"Error parsing message: {e}")
                    yield f"data: {json.dumps({'type': 'error', 'content': 'Xin lỗi, đã có lỗi xảy ra. Bạn vui lòng thử lại.'})}\n\n"
                    continue
                if chat_message.type == "human" and chat_message.content == user_input.message:
                    continue
                if chat_message.type == "ai":  # remember for the log before anything is stripped
                    if chat_message.tool_calls:
                        tools.update(c["name"] for c in chat_message.tool_calls)
                    elif chat_message.content:
                        answer = chat_message.content
                if not settings.DEBUG:
                    # never expose tool inputs/results (internal ids, raw records) to the browser
                    if chat_message.type == "tool":
                        continue
                    if chat_message.type == "ai" and chat_message.tool_calls:
                        if not chat_message.content:
                            continue
                        chat_message.tool_calls = []
                yield f"data: {json.dumps({'type': 'message', 'content': chat_message.model_dump()})}\n\n"

            if stream_mode == "messages":
                if not user_input.stream_tokens:
                    continue
                msg, metadata = event
                if "skip_stream" in metadata.get("tags", []):
                    continue

                if not isinstance(msg, AIMessageChunk):
                    continue
                content = remove_tool_calls(msg.content)
                if content:
                    token_text.append(convert_message_content_to_string(content))
                    yield f"data: {json.dumps({'type': 'token', 'content': convert_message_content_to_string(content)})}\n\n"
    except GeneratorExit:
        # Handle GeneratorExit gracefully
        logger.info("Stream closed by client")
        return
    except CancelledError:
        # Handle CancelledError gracefully
        logger.info("Stream cancelled")
        return
    except Exception as e:
        err = str(e)[:500]
        logger.error(f"Error in message generator: {e}")
        # never send provider error details (org ids, limits) to the browser unless debugging
        busy = "Xin lỗi, trợ lý đang quá tải. Bạn vui lòng thử lại sau khoảng 1 phút." if getattr(e, "status_code", 0) == 429 else "Xin lỗi, trợ lý đang bận. Bạn vui lòng thử lại sau ít phút."
        shown_err = str(e) if settings.DEBUG else busy
        yield f"data: {json.dumps({'type': 'error', 'content': shown_err})}\n\n"
    finally:
        await tenancy.add_tokens(user["shop"], used)
        await save_log(run_id=str(run_id), shop_id=user["shop"], thread_key=kwargs["config"]["configurable"]["thread_id"],
                       customer_id=user["sub"], customer_name=user.get("name", ""), agent_id=user_input.agent_id or "",
                       model=settings.DEFAULT_MODEL or "", question=user_input.message,
                       answer=answer if isinstance(answer, str) and answer else "".join(token_text),
                       tools=sorted(tools), latency_ms=int((time.time() - t0) * 1000), error=err, miss=int(miss))
        if not err and answer:
            ups = _followups(tools, user_input.message, miss)
            if ups:
                yield f"data: {json.dumps({'type': 'suggest', 'items': ups})}\n\n"
        yield f"data: {json.dumps({'type': 'end'})}\n\n"


class FeedbackIn(BaseModel):
    run_id: str = Field(max_length=40)
    value: int = Field(ge=-1, le=1, description="1 = thumbs up, -1 = thumbs down, 0 = clear")
    note: str = Field(default="", max_length=500)


@chat_router.post("/feedback", dependencies=[Depends(per_user("feedback", 60, 60))])
async def feedback(body: FeedbackIn, user: dict = Depends(current_user)):
    """Thumbs up/down on one answer. A customer can only rate their own answers."""
    async with async_session_maker() as s:
        row = await s.get(ChatLog, body.run_id)
        if not row or row.shop_id != user["shop"] or row.customer_id != user["sub"]:
            raise HTTPException(status_code=404, detail="Not found")
        row.feedback, row.feedback_note = body.value, body.note
        await s.commit()
    return {"ok": True}




class HandoffIn(BaseModel):
    thread_id: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=500)


@chat_router.post("/handoff", dependencies=[Depends(per_user("handoff", 5, 3600))])
async def request_handoff(body: HandoffIn, bg: BackgroundTasks, user: dict = Depends(current_user)):
    """The customer asks to talk to a person. One open request per conversation."""
    from sqlalchemy import select
    key = thread_key(user, body.thread_id)
    async with async_session_maker() as s:
        existing = (await s.execute(select(Handoff).where(Handoff.shop_id == user["shop"], Handoff.thread_key == key, Handoff.status == "open"))).scalars().first()
        if existing:
            return {"ok": True, "already_open": True}
        now = datetime.now()
        s.add(Handoff(id=str(uuid4()), shop_id=user["shop"], thread_key=key, customer_id=user["sub"], customer_name=user.get("name", ""),
                      note=body.note.strip(), status="open", create_time=now, edit_time=now))
        await s.commit()
    bg.add_task(notify_staff, f"Khách {user.get('name') or user['sub']} cần nhân viên hỗ trợ ({user['shop_name']})\n{body.note.strip()}", user["shop"])
    return {"ok": True, "already_open": False}
