"""Attacker's-eye tests over real HTTP routes (TestClient on the full app). Every test is something that must be REFUSED.
Run from backend/:  uv run --no-sync --with pytest python -m pytest tests -q"""
import base64, hashlib, hmac, io, json, time, zipfile

import pytest
from fastapi.testclient import TestClient

from tests.test_multishop import run, async_session_maker, shops, auth, _docx_bytes  # sets env + throwaway DB first
import main
from core.config import settings
from db.models.chat_log import ChatLog
from db.models.clarify import Clarification
from db.models.handoff import Handoff
from db.models.integrations import ShopConnector, WebSource
from db.models.shop import Shop
from core import connectors

SECRET = {"sa": "secret-a", "sb": "secret-b"}


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    from core import ratelimit
    ratelimit._hits.clear()  # every test starts from a clean per-IP window (all TestClient calls share one IP)


async def _seed():
    from db.database import create_db_and_tables
    await create_db_and_tables()  # main import registered every model
    async with async_session_maker() as s:
        await s.merge(Shop(key="sb", name="Shop B", secret="secret-b", admin_hash=shops.hash_password("pw-b")))
        await s.merge(ChatLog(run_id="runB", shop_id="sb", thread_key="sb:7:t1", customer_id=7, customer_name="B", question="q-b-secret",
                              answer="a", miss=1))
        await s.merge(Handoff(id="hB", shop_id="sb", thread_key="sb:7:t1", customer_id=7))
        await s.merge(Clarification(id="cB", shop_id="sb", kind="stock_check", sku="X"))
        await s.merge(WebSource(id="wB", shop_id="sb", url="https://b.vn/"))
        await s.merge(ShopConnector(shop_id="sb", platform="shopify", base_url="https://b.myshopify.com",
                                    secret_enc=connectors.encrypt({"token": "B-API-TOKEN-123"})))
        await s.commit()


run(_seed())
client = TestClient(main.app)


def tok(shop, sub=1, secret=None, **claims):
    return auth.make_token({"sub": sub, "name": "n", "shop": shop, **claims}, secret=secret or SECRET[shop])


def H(t):
    return {"Authorization": f"Bearer {t}"}


ADMIN_A = H(tok("sa", 0, role="admin"))
CUSTOMER_A = H(tok("sa", 1))

ADMIN_ROUTES = ["/admin/summary", "/admin/conversations", "/admin/unanswered", "/admin/handoffs", "/admin/knowledge",
                "/admin/web-sources", "/admin/connector", "/admin/clarifications"]


@pytest.mark.parametrize("path", ADMIN_ROUTES)
def test_admin_requires_a_token_and_the_admin_role(path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers=H("garbage")).status_code == 401
    assert client.get(path, headers=CUSTOMER_A).status_code == 403  # a customer token is not an admin token
    assert client.get(path, headers=ADMIN_A).status_code == 200


def test_chat_requires_token():
    assert client.post("/chat/invoke", json={"message": "hi"}).status_code == 401
    assert client.post("/chat/stream", json={"message": "hi"}).status_code == 401
    assert client.post("/chat/handoff", json={}).status_code == 401


def _forge(claims, sig=""):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{b({'alg': 'none', 'typ': 'JWT'})}.{b(claims)}.{sig}"


def test_forged_tokens_are_rejected():
    exp = int(time.time()) + 600
    for t in (_forge({"sub": 0, "role": "admin", "shop": "sa", "exp": exp}),                 # alg none, no signature
              tok("sa", 0, secret="secret-b", role="admin"),                                  # signed with another shop's secret
              tok("sa", 0, secret="default-secret", role="admin"),                            # signed with the default secret
              tok("sb", 0, secret="secret-a", role="admin"),                                  # shop A secret claiming shop B
              auth.make_token({"sub": 0, "role": "admin", "shop": "../../x"}, secret="secret-a"),
              auth.make_token({"sub": 0, "role": "admin"}, secret="secret-a"),               # no shop claim = default shop
              auth.make_token({"sub": 1, "shop": "sa"}, ttl=-10, secret="secret-a")):         # expired
        assert client.get("/admin/summary", headers=H(t)).status_code in (401, 403), t[:30]
    good = tok("sa", 0, role="admin")
    head, body, sig = good.split(".")
    tampered_body = base64.urlsafe_b64encode(json.dumps({"sub": 0, "role": "admin", "shop": "sb", "exp": exp}).encode()).rstrip(b"=").decode()
    assert client.get("/admin/summary", headers=H(f"{head}.{tampered_body}.{sig}")).status_code == 401  # edited claims, old signature


def test_admin_of_shop_a_cannot_touch_shop_b():
    a = ADMIN_A
    assert client.get("/admin/conversations/sb:7:t1", headers=a).status_code == 404
    assert "q-b-secret" not in client.get("/admin/conversations", headers=a).text
    assert "q-b-secret" not in client.get("/admin/unanswered", headers=a).text
    assert client.post("/admin/unanswered/runB/resolve", json={"action": "dismiss"}, headers=a).status_code == 404
    assert client.post("/admin/handoffs/hB/done", headers=a).status_code == 404
    assert client.post("/admin/clarifications/cB/resolve", json={"action": "dismiss"}, headers=a).status_code == 404
    assert client.post("/admin/web-sources/wB/refresh", headers=a).status_code == 404
    assert client.delete("/admin/web-sources/wB", headers=a).status_code == 404
    assert client.delete("/admin/customers/7/data", headers=a).json() == {"chat_logs_deleted": 0, "handoffs_deleted": 0, "leads_deleted": 0}
    assert client.get("/admin/connector", headers=a).json() is None  # shop A has no connector; B's is invisible
    async def still_there():
        async with async_session_maker() as s:
            return await s.get(ChatLog, "runB"), await s.get(Handoff, "hB"), await s.get(WebSource, "wB")
    assert all(run(still_there()))


def test_customer_cannot_rate_another_shops_answer():
    assert client.post("/chat/feedback", json={"run_id": "runB", "value": -1}, headers=CUSTOMER_A).status_code == 404


def test_agent_config_cannot_override_shop_or_identity():
    for key in ("shop", "user_id", "shop_name", "thread_id", "model"):
        r = client.post("/chat/invoke", json={"message": "hi", "agent_config": {key: "sb"}}, headers=CUSTOMER_A)
        assert r.status_code == 422, key


def test_admin_login_is_uniform_and_rate_limited():
    msgs = set()
    for shop, pw in (("sa", "wrong"), ("nope", "x"), ("sb", "pw-a")):
        r = client.post("/admin/login", json={"shop": shop, "password": pw})
        assert r.status_code == 401
        msgs.add(r.json()["detail"])
    assert len(msgs) == 1  # no hint whether the shop exists
    codes = [client.post("/admin/login", json={"shop": "sa", "password": f"guess{i}"}).status_code for i in range(8)]
    assert 429 in codes  # per-IP brute force limit kicks in


def test_dev_login_is_off_by_default():
    assert client.post("/auth/dev-login", json={"code": "KH001"}).status_code == 404


def _up(path, name, data, headers=ADMIN_A):
    return client.post(path, files={"file": (name, data)}, headers=headers)


def test_upload_abuse():
    assert _up("/admin/knowledge", "x.docx", b"not a zip").status_code == 422
    assert _up("/admin/knowledge", "x.exe", b"MZ").status_code == 422
    assert _up("/admin/knowledge", "big.txt", b"a" * (5 * 1024 * 1024 + 10)).status_code == 422
    assert _up("/admin/knowledge", ".hidden.md", b"x").status_code == 422
    assert _up("/admin/knowledge", "x.pdf", b"%PDF-1.4 garbage").status_code == 422
    assert _up("/admin/products", "p.csv", b"sku,name\nA,B\n").status_code == 422  # missing columns
    assert _up("/admin/knowledge", "ok.md", b"hello").status_code == 200
    assert _up("/admin/knowledge", "ok.md", b"hello", headers=CUSTOMER_A).status_code == 403
    assert _up("/admin/knowledge", "ok.md", b"hello", headers={}).status_code == 401


def test_decompression_and_entity_bombs_are_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "<a>" + "A" * (60 * 1024 * 1024) + "</a>")  # ~60 MB unpacked, tiny on the wire
    assert len(buf.getvalue()) < 5 * 1024 * 1024
    assert _up("/admin/knowledge", "bomb.docx", buf.getvalue()).status_code == 422
    xml = ('<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'
           '<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;"><!ENTITY d "&c;&c;&c;&c;&c;&c;&c;&c;&c;&c;">'
           '<!ENTITY e "&d;&d;&d;&d;&d;&d;&d;&d;&d;&d;"><!ENTITY f "&e;&e;&e;&e;&e;&e;&e;&e;&e;&e;">]>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>&f;</w:t></w:r></w:p></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    t0 = time.time()
    r = _up("/admin/knowledge", "ent.docx", buf.getvalue())
    assert time.time() - t0 < 5  # must not hang or eat memory
    assert r.status_code in (200, 422)
    if r.status_code == 200:  # parsed: the stored text must not have exploded
        assert len(r.json()["stored"]) < 100 and r.json()["chars"] < 5_000_000


def test_delete_cannot_leave_the_shop_folder():
    for name in ("..", "...", "%2e%2e", "a%2f..%2f..%2fx.md", "..%5c..%5cx"):
        assert client.delete(f"/admin/knowledge/{name}", headers=ADMIN_A).status_code in (404, 422), name


def test_ssrf_through_admin_endpoints():
    for url in ("http://127.0.0.1:8000/", "http://localhost/", "http://169.254.169.254/latest/meta-data/", "http://10.0.0.1/",
                "file:///etc/passwd", "http://[::1]/", "https://user:pw@127.0.0.1/"):
        assert client.post("/admin/web-sources", json={"url": url}, headers=ADMIN_A).status_code == 422, url
        r = client.put("/admin/connector", json={"platform": "shopify", "base_url": url, "token": "t"}, headers=ADMIN_A)
        assert r.status_code == 422, url
    assert client.put("/admin/connector", json={"platform": "evilplatform", "base_url": "https://x.vn", "token": "t"}, headers=ADMIN_A).status_code == 422


def test_connector_credentials_never_come_back():
    r = client.get("/admin/connector", headers=H(tok("sb", 0, role="admin")))
    assert r.status_code == 200 and "B-API-TOKEN-123" not in r.text and "secret" not in r.text.lower().replace("last_status", "")
    async def raw():
        async with async_session_maker() as s:
            return (await s.get(ShopConnector, "sb")).secret_enc
    assert "B-API-TOKEN-123" not in run(raw())  # encrypted at rest


def test_channel_webhooks_need_valid_signatures(monkeypatch):
    assert client.post("/channels/messenger", json={"entry": []}).status_code in (403, 503)
    assert client.post("/channels/zalo", json={"event_name": "user_send_text"}).status_code in (403, 503)
    assert client.get("/channels/messenger", params={"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "c"}).status_code == 403
    monkeypatch.setattr(settings, "FB_APP_SECRET", "appsecret"); monkeypatch.setattr(settings, "FB_PAGE_TOKEN", "pt"); monkeypatch.setattr(settings, "FB_VERIFY_TOKEN", "vt")
    body = json.dumps({"entry": []}).encode()
    assert client.post("/channels/messenger", content=body, headers={"x-hub-signature-256": "sha256=deadbeef"}).status_code == 403
    assert client.post("/channels/messenger", content=body).status_code == 403
    good = "sha256=" + hmac.new(b"appsecret", body, hashlib.sha256).hexdigest()
    assert client.post("/channels/messenger", content=body, headers={"x-hub-signature-256": good}).status_code == 200
    assert client.get("/channels/messenger", params={"hub.mode": "subscribe", "hub.verify_token": "vt", "hub.challenge": "42"}).text == "42"
    monkeypatch.setattr(settings, "ZALO_APP_ID", "app"); monkeypatch.setattr(settings, "ZALO_OA_SECRET", "oasecret"); monkeypatch.setattr(settings, "ZALO_OA_ACCESS_TOKEN", "t")
    zb = json.dumps({"event_name": "user_follow", "timestamp": "1", "sender": {"id": "u"}}).encode()
    assert client.post("/channels/zalo", content=zb, headers={"x-zevent-signature": "mac=bad"}).status_code == 403
    mac = hashlib.sha256(f"app{zb.decode()}1oasecret".encode()).hexdigest()
    assert client.post("/channels/zalo", content=zb, headers={"x-zevent-signature": f"mac={mac}"}).status_code == 200


def test_legacy_unauthenticated_routers_follow_debug_flag():
    paths = {r.path for r in main.app.routes}
    assert settings.DEBUG is False  # the test env runs production-like
    assert not any(p.startswith(("/department", "/employee")) for p in paths)
