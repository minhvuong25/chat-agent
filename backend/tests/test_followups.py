"""Web-only stock questions, call-back leads (privacy + isolation), Zalo refresh-failure alert.
Run from backend/:  uv run --no-sync --with pytest python -m pytest tests -q"""
from datetime import datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from tests.test_security_http import client, ADMIN_A, H, tok  # sets env, DB, both shops
from tests.test_multishop import run, async_session_maker
from core import channels, leads
from core.chat_log import save_log
from db.models.chat_log import ChatLog
from db.models.lead import Lead

ADMIN_B = H(tok("sb", 0, role="admin"))


@pytest.fixture
def alerts(monkeypatch):
    sent = []
    async def fake(text, shop=None): sent.append(text)
    for mod in (leads, channels):
        monkeypatch.setattr(mod, "notify_staff", fake)
    import core.clarify as clarify
    monkeypatch.setattr(clarify, "notify_staff", fake)
    return sent


def test_stock_question_about_a_web_only_product_reaches_the_owner(alerts):
    from core.clarify import request_stock_check
    assert run(request_stock_check("sa", "Bo doi nguon 36VDC/50A")) is True   # not in the product list: asked by name
    assert run(request_stock_check("sa", "Bo doi nguon 36VDC/50A")) is False   # one open item per product
    assert run(request_stock_check("sa", "")) is False
    items = [i for i in client.get("/admin/clarifications", headers=ADMIN_A).json() if i["name"] == "Bo doi nguon 36VDC/50A"]
    assert len(items) == 1 and items[0]["sku"] == "" and "website" in items[0]["source"]
    assert any("Bo doi nguon 36VDC/50A" in a for a in alerts)
    assert client.post(f"/admin/clarifications/{items[0]['id']}/resolve", json={"action": "set", "value": 3}, headers=ADMIN_A).status_code == 200
    assert not [i for i in client.get("/admin/clarifications", headers=ADMIN_B).json() if "36VDC" in i["name"]]  # other shop


def test_phone_number_detection():
    assert leads.phones_in("goi minh 0912345678 nhe") == ["0912345678"]
    assert leads.phones_in("sdt: 0912 345 678 / 0912.345.678") == ["0912345678"]
    assert leads.phones_in("+84 912 345 679") == ["0912345679"]
    assert leads.phones_in("don hang 12345 gia 159000 nam 2026") == []
    assert leads.phones_in("") == []


def _log(shop, cid, q, name="Mai"):
    run(save_log(run_id=str(uuid4()), shop_id=shop, customer_id=cid, customer_name=name, thread_key=f"{shop}:{cid}:t", question=q,
                 answer="ok", tools=[], latency_ms=1, error="", miss=0, agent_id="", model=""))


def test_leads_are_captured_deduped_isolated_and_masked_in_the_log(alerts):
    _log("sa", 5, "ao thun gia sao? goi lai cho minh 0911 222 333 nhe")
    _log("sa", 5, "so cua minh 0911222333")          # same phone again: no second lead, no second alert
    _log("sb", 6, "lien he 0933444555", name="Binh")
    a = client.get("/admin/leads", headers=ADMIN_A).json()
    assert [l["phone"] for l in a if l["phone"] == "0911222333"] == ["0911222333"]
    assert not any(l["phone"] == "0933444555" for l in a)               # shop B's lead is invisible to A
    assert "0911 222 333" not in a[0]["context"] and "0911222333" not in a[0]["context"]  # masked inside the context text
    assert sum("0911222333" in x for x in alerts) == 1
    async def logged():
        async with async_session_maker() as s:
            return (await s.execute(select(ChatLog.question).where(ChatLog.customer_id == 5))).scalars().all()
    assert all("0911" not in q for q in run(logged()))                  # the chat log itself never stores the raw number
    lead_id = next(l["id"] for l in a if l["phone"] == "0911222333")
    assert client.post(f"/admin/leads/{lead_id}/done", headers=ADMIN_B).status_code == 404   # B cannot touch A's lead
    assert client.post(f"/admin/leads/{lead_id}/done", headers=ADMIN_A).status_code == 200
    assert not any(l["id"] == lead_id for l in client.get("/admin/leads", headers=ADMIN_A).json())
    assert any(l["id"] == lead_id for l in client.get("/admin/leads?status=done", headers=ADMIN_A).json())
    assert client.get("/admin/summary", headers=ADMIN_A).json()["leads_open"] >= 0


def test_leads_follow_retention_and_erasure(alerts):
    from core.retention import purge_old
    _log("sa", 8, "goi 0944555666", name="Cuc")
    r = client.delete("/admin/customers/8/data", headers=ADMIN_A).json()
    assert r["leads_deleted"] == 1 and r["chat_logs_deleted"] >= 1
    _log("sa", 9, "goi 0955666777")
    async def age():
        async with async_session_maker() as s:
            row = (await s.execute(select(Lead).where(Lead.phone == "0955666777"))).scalars().one()
            row.create_time = datetime.now() - timedelta(days=200)
            await s.commit()
    run(age())
    run(purge_old(90))
    assert not any(l["phone"] == "0955666777" for l in client.get("/admin/leads", headers=ADMIN_A).json())  # purged by age


def test_zalo_refresh_failure_alerts_once_a_day(alerts, monkeypatch):
    run(channels.save_creds("sa", "zalo", {"app_id": "a", "oa_secret": "s", "access_token": "t", "refresh_token": "r"}))
    channels._alerted.clear()
    monkeypatch.setattr(channels, "http", lambda: httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"error": -118, "error_description": "refresh token expired"}))))
    assert run(channels.refresh_zalo("sa")) is False
    assert run(channels.refresh_zalo("sa")) is False
    zalo = [a for a in alerts if "Zalo" in a]
    assert len(zalo) == 1 and "expired" in zalo[0]
