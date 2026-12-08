"""Operator console, per-shop websites / quota / branding. Run from backend/:  .venv/Scripts/python -m pytest tests/test_tenancy.py -q
(throwaway SQLite DB; needs no LLM)."""
import asyncio, os, sys, tempfile
from pathlib import Path

tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite+aiosqlite:///{tmp}/t.db", KNOWLEDGE_DIR=f"{tmp}/k",
                  CHAT_JWT_SECRET="default-secret", ADMIN_PASSWORD="adminpw", SUPER_ADMIN_PASSWORD="op-pw",
                  DEBUG="False", ALLOW_DEV_LOGIN="False")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import pytest
from fastapi import HTTPException
from core import auth, shops, tenancy
import db.models.integrations, db.models.tenancy  # noqa: F401 register tables
from db.database import create_db_and_tables
from api import super_routes, public_routes, admin_routes, auth_routes


def run(c):
    return asyncio.run(c)


run(create_db_and_tables())


def op_token():
    return run(super_routes.super_login(super_routes.SuperLogin(password="op-pw")))["token"]


def test_origin_parsing_rejects_header_injection():
    assert tenancy.parse_origins("https://A.com/  http://b.test:8080, https://*.c.vn") == ["https://a.com", "http://b.test:8080", "https://*.c.vn"]
    for bad in ("https://a.com; script-src *", "javascript:alert(1)", "https://a.com/path", "a.com", "https://a.com\r\nX: y", "*"):
        with pytest.raises(ValueError):
            tenancy.parse_origins(bad)


def test_operator_login_and_token_isolation():
    with pytest.raises(HTTPException):
        run(super_routes.super_login(super_routes.SuperLogin(password="nope")))
    user = run(auth.current_user(f"Bearer {op_token()}"))
    assert run(auth.super_user(user))["role"] == "super"
    # a customer's admin token, a default-secret token and a forged '_super' token are all refused
    created = run(super_routes.create_shop(super_routes.ShopNew(key="acme", name="Acme", domains="https://acme.vn"), user))
    for tok in (auth.make_token({"sub": 0, "role": "admin", "shop": "acme"}, secret=created["secret"]),
                auth.make_token({"sub": 0, "role": "super", "shop": "_super"}),
                auth.make_token({"sub": 0, "role": "super", "shop": "default"}),
                auth.make_token({"sub": 0, "role": "super", "shop": "acme"}, secret=created["secret"]),
                auth.make_token({"sub": 0, "role": "super", "shop": "_super"}, secret=created["secret"])):
        with pytest.raises(HTTPException):
            run(auth.super_user(run(auth.current_user(f"Bearer {tok}"))))


def test_create_shop_rules():
    user = run(auth.current_user(f"Bearer {op_token()}"))
    for key in ("default", "_super", "A", "../x", "x" * 50):
        with pytest.raises(HTTPException):
            run(super_routes.create_shop(super_routes.ShopNew(key=key, name="x"), user))
    run(super_routes.create_shop(super_routes.ShopNew(key="dup-shop", name="D"), user))
    with pytest.raises(HTTPException) as e:
        run(super_routes.create_shop(super_routes.ShopNew(key="dup-shop", name="D"), user))
    assert e.value.status_code == 409
    got = run(super_routes.create_shop(super_routes.ShopNew(key="newshop", name="N"), user))
    # the generated admin password works for that shop only
    assert run(admin_routes.admin_login(admin_routes.AdminLogin(shop="newshop", password=got["admin_password"])))["token"]
    with pytest.raises(HTTPException):
        run(admin_routes.admin_login(admin_routes.AdminLogin(shop="dup-shop", password=got["admin_password"])))


def test_public_info_and_origins():
    user = run(auth.current_user(f"Bearer {op_token()}"))
    run(super_routes.create_shop(super_routes.ShopNew(key="pub", name="Pub Shop", domains="https://pub.vn https://www.pub.vn"), user))
    run(tenancy.save_config("pub", bot_name="Bin", color="#F5821F"))
    info = run(public_routes.shop_info("pub"))
    assert (info["name"], info["bot_name"], info["color"], info["enabled"]) == ("Pub Shop", "Bin", "#F5821F", True)
    assert run(public_routes.shop_origins("pub"))["origins"] == ["https://pub.vn", "https://www.pub.vn"]
    for key in ("_super", "nope"):
        with pytest.raises(HTTPException):
            run(public_routes.shop_info(key))
        with pytest.raises(HTTPException):
            run(public_routes.shop_origins(key))
    with pytest.raises(HTTPException):  # the operator pseudo-shop must never hand out guest tokens
        run(auth_routes.guest(auth_routes.Guest(shop="_super")))


def test_config_validation():
    with pytest.raises(ValueError):
        run(tenancy.save_config("default", color="red"))
    with pytest.raises(ValueError):
        run(tenancy.save_config("default", daily_limit=-1))
    with pytest.raises(ValueError):
        run(tenancy.save_config("default", greeting="x" * 201))
    run(tenancy.save_config("default", color="#112233", greeting="  Xin   chào  "))
    assert run(tenancy.get_config("default")).greeting == "Xin chào"
    run(tenancy.save_config("default", color=""))  # "" clears
    assert run(tenancy.get_config("default")).color == ""


def test_daily_limit_and_switch():
    user = run(auth.current_user(f"Bearer {op_token()}"))
    run(super_routes.create_shop(super_routes.ShopNew(key="quota", name="Q", daily_limit=2), user))
    run(tenancy.gate("quota")); run(tenancy.gate("quota"))
    with pytest.raises(HTTPException) as e:
        run(tenancy.gate("quota"))
    assert e.value.status_code == 429
    run(tenancy.gate("pub"))  # another shop is not affected (no limit)
    run(super_routes.edit_shop("quota", super_routes.ShopEdit(daily_limit=0), user))
    run(tenancy.gate("quota"))  # 0 = unlimited again
    run(super_routes.edit_shop("quota", super_routes.ShopEdit(active=False), user))
    with pytest.raises(HTTPException):
        run(tenancy.gate("quota"))
    use = run(tenancy.usage())
    assert use["quota"]["today_messages"] == 3
    run(tenancy.add_tokens("quota", 120))
    assert run(tenancy.usage())["quota"]["tokens"] == 120


def test_admin_cannot_touch_operator_settings():
    got = run(super_routes.create_shop(super_routes.ShopNew(key="own", name="Own", domains="https://own.vn", daily_limit=5),
                                       run(auth.current_user(f"Bearer {op_token()}"))))
    adm = {"shop": "own", "shop_name": "Own", "role": "admin"}
    run(admin_routes.put_config(admin_routes.BrandIn(bot_name="Mia", persona="Nói ngắn gọn"), adm))
    cfg = run(admin_routes.get_config(adm))
    assert (cfg["bot_name"], cfg["domains"], cfg["daily_limit"]) == ("Mia", ["https://own.vn"], 5)
    assert not hasattr(admin_routes.BrandIn(), "domains") and not hasattr(admin_routes.BrandIn(), "daily_limit")


def test_suggestions_and_contacts():
    ok = tenancy.parse_contacts("Tư vấn Zalo | 088.60.60.660 | https://zalo.me/0886060660\nHỗ trợ kỹ thuật | 0945.746.764\n\n")
    assert ok[0] == {"label": "Tư vấn Zalo", "value": "088.60.60.660", "url": "https://zalo.me/0886060660"}
    assert ok[1]["url"] == "tel:0945746764"  # a phone number without a link becomes a tel: link
    assert tenancy.contacts_text(ok, plain=True).splitlines()[1] == "Hỗ trợ kỹ thuật | 0945.746.764"
    for bad in ("only label", "a | b | javascript:alert(1)", "a | b | c | d", "\n".join(f"x{i} | 0900000000" for i in range(5))):
        with pytest.raises(ValueError):
            tenancy.parse_contacts(bad)
    assert tenancy.parse_suggestions("  Giá   hệ 5kWp?\n\nBảo hành bao lâu? ") == ["Giá hệ 5kWp?", "Bảo hành bao lâu?"]
    for bad in ("\n".join("q"*5 for _ in range(5)), "x" * 101):
        with pytest.raises(ValueError):
            tenancy.parse_suggestions(bad)
    run(tenancy.save_config("default", suggestions="Giá bao nhiêu?", contacts="Zalo | 0886060660"))
    c = run(tenancy.get_config("default"))
    assert c.suggestions == ["Giá bao nhiêu?"] and c.contacts[0]["url"] == "tel:0886060660"
    assert run(public_routes.shop_info("default"))["contacts"][0]["label"] == "Zalo"
    run(tenancy.save_config("default", suggestions="", contacts=""))


def test_notifications_go_to_the_right_shop(monkeypatch):
    from core import notify
    from db.models.tenancy import ShopNotify
    sent = []

    async def fake(dest, text, own):
        sent.append((sorted(dest), own))
        return ""
    monkeypatch.setattr(notify, "_deliver", fake)
    monkeypatch.setattr(notify.settings, "HANDOFF_WEBHOOK_URL", "https://operator.example/hook")
    run(notify.notify_staff("a", "no-own"))      # shop without its own channel -> operator's channel
    run(notify.notify_staff("b"))                # operator-level alert
    SECRET = "123456789:" + "Zq9X" * 9
    run(notify.save_dest("acme", SECRET, "-100123456"))
    run(notify.notify_staff("c", "acme"))        # shop with its own channel -> only that one
    assert sent == [(["webhook"], False), (["webhook"], False), (["tg_chat", "tg_token"], True)]
    # the token is encrypted at rest and never returned by the admin API
    async def raw():
        from db.database import async_session_maker
        async with async_session_maker() as s:
            return (await s.get(ShopNotify, "acme")).secret_enc
    assert "Zq9X" not in run(raw())
    info = run(admin_routes.get_notify({"shop": "acme", "shop_name": "Acme", "role": "admin"}))
    assert info["telegram_set"] and info["telegram_chat"] == "-100123456" and "Zq9X" not in str(info)


def test_notify_input_validation(monkeypatch):
    from core import notify
    for kw in ({"tg_token": "bad", "tg_chat": "123456"}, {"tg_token": "123456789:" + "A" * 35, "tg_chat": "not a chat"},
               {"tg_token": "123456789:" + "A" * 35},  # token without chat id
               {"webhook": "http://example.com/x"}, {"webhook": "https://localhost/x"}, {"webhook": "https://127.0.0.1/x"},
               {"webhook": "https://169.254.169.254/latest"}, {"webhook": "https://user:pw@example.com/x"}):
        with pytest.raises(ValueError):
            run(notify.save_dest("val-shop", **kw))
    run(notify.save_dest("acme", tg_token="", tg_chat="", webhook=""))  # "" clears everything
    assert run(notify.get_dest("acme")) == {}
