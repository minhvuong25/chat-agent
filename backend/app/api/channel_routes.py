"""Messenger + Zalo OA webhooks -> the same agent as the website chat, one webhook URL per shop:
  /channels/messenger/{shop}   /channels/zalo/{shop}     (/channels/messenger and /channels/zalo = shop 'default')

Channel users have no website login, so they get a stable synthetic id: order lookups match on customer id, so they
return nothing (no order data leaks over a public channel). Their conversations are logged like web chats.
"""
import hashlib, hmac, json, logging, time
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import PlainTextResponse
from langchain_core.messages import AIMessage

from ai.agent.agents import DEFAULT_AGENT, get_agent
from api.chat_routes import _handle_input
from api.schema.chatSchema import UserInput
from core import channels, tenancy
from core.chat_log import miss_since_last_human, save_log, tools_since_last_human
from core.config import settings
from core.ratelimit import _check
from core.shops import get_shop

log = logging.getLogger(__name__)
channel_router = APIRouter(prefix="/channels", tags=["channels"])
def _no():
    return HTTPException(403, "Forbidden")  # same answer for unknown shop, unconfigured channel and bad signature


def _uid(shop: str, channel: str, sender: str) -> int:
    return int(hashlib.sha256(f"{shop}:{channel}:{sender}".encode()).hexdigest()[:12], 16)


async def _answer(shop: str, channel: str, sender: str, text: str) -> str:
    _check(f"chan:{shop}:{channel}:{sender}", settings.CHAT_RATE_PER_MIN, 60)
    await tenancy.gate(shop)  # shop switched off / out of messages today
    info = await get_shop(shop)
    user = {"sub": _uid(shop, channel, sender), "name": "", "shop": shop, "shop_name": info.name if info else settings.SHOP_NAME}
    agent = get_agent(DEFAULT_AGENT)
    kwargs, run_id = await _handle_input(UserInput(message=text, thread_id=f"{channel}-{sender}"), agent, user)
    t0, answer, tools, miss, err = time.time(), "", [], False, ""
    try:
        out = await agent.ainvoke(**kwargs)
        last = next((m for m in reversed(out["messages"]) if isinstance(m, AIMessage) and m.content), None)
        answer = last.content if last and isinstance(last.content, str) else "Xin lỗi, mình chưa trả lời được."
        tools, miss = tools_since_last_human(out["messages"]), miss_since_last_human(out["messages"])
        return answer
    except Exception as e:
        err = str(e)[:500]
        raise
    finally:  # logged like web chats, so admin sees these conversations, misses and errors
        await save_log(run_id=str(run_id), shop_id=shop, thread_key=kwargs["config"]["configurable"]["thread_id"], customer_id=user["sub"],
                       customer_name="", agent_id=DEFAULT_AGENT, model=settings.DEFAULT_MODEL or "", question=text, answer=answer,
                       tools=tools, latency_ms=int((time.time() - t0) * 1000), error=err, miss=int(miss))


async def _handle(shop: str, channel: str, sender: str, text: str, send) -> None:
    try:
        reply = await _answer(shop, channel, sender, text)
    except HTTPException as e:  # rate limited, or the shop is switched off / out of messages
        reply = str(e.detail)
    except Exception as e:
        log.error("%s/%s reply failed: %s", shop, channel, e)
        reply = "Xin lỗi, trợ lý đang bận. Bạn vui lòng thử lại sau ít phút."
    try:
        await send(shop, sender, reply[:1900])
    except Exception as e:
        log.error("%s/%s send failed: %s", shop, channel, e)
        await channels.note_error(shop, channel, f"gửi tin thất bại: {e}")


# ---- Messenger ----
async def _send_fb(shop: str, psid: str, text: str):
    c = await channels.get_creds(shop, "messenger")
    async with channels.http() as cl:
        r = await cl.post("https://graph.facebook.com/v19.0/me/messages", params={"access_token": c["page_token"]},
                          json={"recipient": {"id": psid}, "messaging_type": "RESPONSE", "message": {"text": text}})
        r.raise_for_status()


async def _fb_verify(shop: str, request: Request):
    c, q = await channels.get_creds(shop, "messenger"), request.query_params
    if c and q.get("hub.mode") == "subscribe" and hmac.compare_digest(q.get("hub.verify_token", ""), c["verify_token"]):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise _no()


async def _fb_webhook(shop: str, request: Request, bg: BackgroundTasks):
    raw, c = await request.body(), await channels.get_creds(shop, "messenger")
    if not c:
        raise _no()
    want = "sha256=" + hmac.new(c["app_secret"].encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(want, request.headers.get("x-hub-signature-256", "")):
        raise _no()
    for entry in json.loads(raw).get("entry", []):
        for ev in entry.get("messaging", []):
            msg = ev.get("message") or {}
            if msg.get("text") and not msg.get("is_echo"):
                bg.add_task(_handle, shop, "fb", ev["sender"]["id"], msg["text"], _send_fb)
    return {"ok": True}  # must answer 200 fast; replies go out in the background


@channel_router.get("/messenger")
async def fb_verify_default(request: Request):
    return await _fb_verify("default", request)


@channel_router.get("/messenger/{shop}")
async def fb_verify_shop(shop: str, request: Request):
    return await _fb_verify(shop, request)


@channel_router.post("/messenger")
async def fb_webhook_default(request: Request, bg: BackgroundTasks):
    return await _fb_webhook("default", request, bg)


@channel_router.post("/messenger/{shop}")
async def fb_webhook_shop(shop: str, request: Request, bg: BackgroundTasks):
    return await _fb_webhook(shop, request, bg)


# ---- Zalo OA ----
async def _send_zalo(shop: str, uid: str, text: str):
    """Zalo answers HTTP 200 even on failure; the real result is the 'error' field. -216/-124 = token expired/invalid."""
    for attempt in (1, 2):
        c = await channels.get_creds(shop, "zalo")
        async with channels.http() as cl:
            r = await cl.post("https://openapi.zalo.me/v3.0/oa/message/cs", headers={"access_token": c["access_token"]},
                              json={"recipient": {"user_id": uid}, "message": {"text": text}})
        err = r.json().get("error", 0)
        if err == 0:
            return
        if attempt == 1 and err in (-216, -124) and await channels.refresh_zalo(shop):
            continue  # token was stale: refreshed, try once more
        raise RuntimeError(f"Zalo error {err}: {r.json().get('message', '')}")


async def _zalo_webhook(shop: str, request: Request, bg: BackgroundTasks):
    raw, c = await request.body(), await channels.get_creds(shop, "zalo")
    if not c:
        raise _no()
    try:
        body = json.loads(raw)
    except ValueError:
        raise _no()
    mac = hashlib.sha256(f"{c['app_id']}{raw.decode()}{body.get('timestamp', '')}{c['oa_secret']}".encode()).hexdigest()
    if not hmac.compare_digest(mac, request.headers.get("x-zevent-signature", "").removeprefix("mac=")):
        raise _no()
    text = (body.get("message") or {}).get("text")
    if body.get("event_name") == "user_send_text" and text:
        bg.add_task(_handle, shop, "zalo", body["sender"]["id"], text, _send_zalo)
    return {"ok": True}


@channel_router.post("/zalo")
async def zalo_webhook_default(request: Request, bg: BackgroundTasks):
    return await _zalo_webhook("default", request, bg)


@channel_router.post("/zalo/{shop}")
async def zalo_webhook_shop(shop: str, request: Request, bg: BackgroundTasks):
    return await _zalo_webhook(shop, request, bg)
