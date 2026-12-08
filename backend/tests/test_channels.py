"""Per-shop Messenger/Zalo channels: routing, signatures, encrypted credentials, Zalo token refresh, logging.
Run from backend/:  uv run --no-sync --with pytest python -m pytest tests -q"""
import hashlib, hmac, json
from datetime import datetime
from types import SimpleNamespace

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select

from tests.test_security_http import client, ADMIN_A, H, tok  # sets env, DB, both shops
from tests.test_multishop import run, async_session_maker
from api import channel_routes
from core import channels
from db.models.chat_log import ChatLog
from db.models.integrations import ShopChannel


def sign(secret: str, body: bytes) -> dict:
    return {"x-hub-signature-256": "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()}


def put(shop_admin, channel, body):
    return client.put(f"/admin/channels/{channel}", json=body, headers=shop_admin)


ADMIN_B = H(tok("sb", 0, role="admin"))
FB = {"app_secret": "app-secret-A", "page_token": "PAGE-TOKEN-A", "verify_token": "verify-A"}


def test_messenger_is_routed_and_verified_per_shop(monkeypatch):
    assert put(ADMIN_A, "messenger", FB).status_code == 200
    assert put(ADMIN_A, "messenger", {"app_secret": "x"}).status_code == 422  # missing fields
    assert put(ADMIN_A, "nonsense", FB).status_code == 404
    body = json.dumps({"entry": [{"messaging": [{"sender": {"id": "PSID1"}, "message": {"text": "ao thun"}}]}]}).encode()

    sent, handled = [], []
    async def fake_answer(shop, channel, sender, text):
        handled.append((shop, channel, sender, text)); return "pong"
    def h(req):
        sent.append((dict(req.url.params), json.loads(req.content))); return httpx.Response(200, json={})
    monkeypatch.setattr(channel_routes, "_answer", fake_answer)
    monkeypatch.setattr(channels, "http", lambda: httpx.AsyncClient(transport=httpx.MockTransport(h)))

    assert client.post("/channels/messenger/sa", content=body, headers=sign("app-secret-A", body)).status_code == 200
    assert handled == [("sa", "fb", "PSID1", "ao thun")]
    assert sent[0][0]["access_token"] == "PAGE-TOKEN-A" and sent[0][1]["recipient"]["id"] == "PSID1" and sent[0][1]["message"]["text"] == "pong"
    # a different shop's secret, an unconfigured shop, an unknown shop and a path trick are all refused identically
    for path, hdr in (("/channels/messenger/sa", sign("app-secret-B", body)), ("/channels/messenger/sb", sign("app-secret-A", body)),
                      ("/channels/messenger/nope", sign("app-secret-A", body)), ("/channels/messenger/..%2f..", sign("app-secret-A", body)),
                      ("/channels/messenger/sa", {})):
        r = client.post(path, content=body, headers=hdr)
        assert r.status_code in (403, 404), path
    assert len(handled) == 1
    # webhook subscription handshake uses that shop's verify token only
    ok = client.get("/channels/messenger/sa", params={"hub.mode": "subscribe", "hub.verify_token": "verify-A", "hub.challenge": "77"})
    assert ok.text == "77"
    assert client.get("/channels/messenger/sb", params={"hub.mode": "subscribe", "hub.verify_token": "verify-A", "hub.challenge": "77"}).status_code == 403


def test_credentials_are_hidden_and_encrypted():
    r = client.get("/admin/channels", headers=ADMIN_A)
    assert r.status_code == 200 and "PAGE-TOKEN-A" not in r.text and "app-secret-A" not in r.text
    by = {c["channel"]: c for c in r.json()}
    assert by["messenger"]["configured"] and by["messenger"]["webhook_path"] == "/channels/messenger/sa"
    b = {c["channel"]: c for c in client.get("/admin/channels", headers=ADMIN_B).json()}
    assert not b["messenger"]["configured"]  # shop B does not see or share A's channel
    async def raw():
        async with async_session_maker() as s:
            return (await s.get(ShopChannel, ("sa", "messenger"))).secret_enc
    assert "PAGE-TOKEN-A" not in run(raw())
    assert client.get("/admin/channels").status_code == 401


ZALO = {"app_id": "app1", "oa_secret": "oa-secret-A", "access_token": "OLD-ACCESS", "refresh_token": "OLD-REFRESH"}


def test_zalo_refreshes_an_expired_token_and_retries(monkeypatch):
    assert put(ADMIN_A, "zalo", ZALO).status_code == 200
    calls = []
    def h(req):
        calls.append(req)
        if req.url.host == "oauth.zaloapp.com":
            assert req.headers["secret_key"] == "oa-secret-A" and b"OLD-REFRESH" in req.content
            return httpx.Response(200, json={"access_token": "NEW-ACCESS", "refresh_token": "NEW-REFRESH", "expires_in": "90000"})
        tokenused = req.headers["access_token"]
        return httpx.Response(200, json={"error": -216, "message": "expired"} if tokenused == "OLD-ACCESS" else {"error": 0})
    monkeypatch.setattr(channels, "http", lambda: httpx.AsyncClient(transport=httpx.MockTransport(h)))
    run(channel_routes._send_zalo("sa", "user1", "hello"))
    assert [c.url.host for c in calls] == ["openapi.zalo.me", "oauth.zaloapp.com", "openapi.zalo.me"]
    c = run(channels.get_creds("sa", "zalo"))
    assert (c["access_token"], c["refresh_token"]) == ("NEW-ACCESS", "NEW-REFRESH")  # refresh token rotated and saved
    async def exp():
        async with async_session_maker() as s:
            return (await s.get(ShopChannel, ("sa", "zalo"))).token_expires
    assert run(exp()) > datetime.now()


def test_zalo_failure_is_reported_not_swallowed(monkeypatch):
    monkeypatch.setattr(channels, "http", lambda: httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"error": -201, "message": "user blocked"}))))
    with pytest.raises(RuntimeError):
        run(channel_routes._send_zalo("sa", "user1", "hello"))  # HTTP 200 + error field must still count as failure


def test_zalo_webhook_signature_is_per_shop():
    body = json.dumps({"event_name": "user_follow", "timestamp": "5", "sender": {"id": "u"}}).encode()
    mac = lambda secret: "mac=" + hashlib.sha256(f"app1{body.decode()}5{secret}".encode()).hexdigest()
    ok = client.post("/channels/zalo/sa", content=body, headers={"x-zevent-signature": mac("oa-secret-A")})
    assert ok.status_code == 200
    assert client.post("/channels/zalo/sa", content=body, headers={"x-zevent-signature": mac("other")}).status_code == 403
    assert client.post("/channels/zalo/sb", content=body, headers={"x-zevent-signature": mac("oa-secret-A")}).status_code == 403
    assert client.post("/channels/zalo/sa", content=b"not json").status_code == 403


def test_channel_conversations_are_logged_under_the_shop(monkeypatch):
    class FakeAgent:
        async def aget_state(self, config): return SimpleNamespace(tasks=[])
        async def ainvoke(self, input, config, **kw):
            return {"messages": [input["messages"][0], AIMessage("Xin chao ban")]}
    monkeypatch.setattr(channel_routes, "get_agent", lambda _id: FakeAgent())
    assert run(channel_routes._answer("sa", "fb", "PSID9", "xin chao")) == "Xin chao ban"
    async def rows():
        async with async_session_maker() as s:
            return (await s.execute(select(ChatLog).where(ChatLog.question == "xin chao"))).scalars().all()
    [row] = run(rows())
    assert row.shop_id == "sa" and row.thread_key.startswith("sa:") and row.answer == "Xin chao ban"
    # the admin of the same shop sees it, the other shop does not
    assert "fb-PSID9" in client.get("/admin/conversations", headers=ADMIN_A).text
    assert "fb-PSID9" not in client.get("/admin/conversations", headers=ADMIN_B).text
    # same sender id on another shop is a different customer
    assert channel_routes._uid("sa", "fb", "PSID9") != channel_routes._uid("sb", "fb", "PSID9")
