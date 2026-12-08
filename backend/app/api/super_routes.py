"""Operator console API (you, the person who sells the chat to many shops): create shops, set their websites,
quota and on/off switch, see usage. Separate from /admin, which is each shop's own back office."""
import asyncio
import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from core import shops, tenancy
from core.auth import make_token, super_user
from core.config import settings
from core.ratelimit import per_ip
from core.shops import DEFAULT, KEY_RE, SUPER, get_shop, hash_password
from db.database import async_session_maker
from db.models.shop import Shop

super_router = APIRouter(prefix="/super", tags=["super"])


class SuperLogin(BaseModel):
    password: str


@super_router.post("/login", dependencies=[Depends(per_ip("super-login", 5, 60))])
async def super_login(body: SuperLogin):
    if not settings.SUPER_ADMIN_PASSWORD:
        raise HTTPException(404, "Not found")  # console disabled until SUPER_ADMIN_PASSWORD is set
    if not hmac.compare_digest(body.password.encode(), settings.SUPER_ADMIN_PASSWORD.encode()):
        await asyncio.sleep(1)  # ponytail: crude slowdown on top of the per-IP limit
        raise HTTPException(401, "Wrong password")
    op = await get_shop(SUPER)
    return {"token": make_token({"sub": 0, "name": "Operator", "role": "super", "shop": SUPER}, ttl=8 * 3600, secret=op.secret)}


def _row(key: str, name: str, cfg: tenancy.Config, use: dict) -> dict:
    u = use.get(key, {})
    return {"key": key, "name": name, "domains": cfg.domains, "daily_limit": cfg.daily_limit, "active": cfg.active, "bot_name": cfg.bot_name,
            "today_messages": u.get("today_messages", 0), "messages": u.get("messages", 0), "tokens": u.get("tokens", 0)}


@super_router.get("/shops")
async def list_shops(_: dict = Depends(super_user)):
    async with async_session_maker() as s:
        rows = (await s.execute(select(Shop).order_by(Shop.create_time))).scalars().all()
    use = await tenancy.usage()
    out = [_row(DEFAULT, settings.SHOP_NAME, await tenancy.get_config(DEFAULT), use)]
    for r in rows:
        out.append(_row(r.key, r.name, await tenancy.get_config(r.key), use))
    return out


class ShopNew(BaseModel):
    key: str
    name: str = Field(min_length=1, max_length=100)
    domains: str = ""
    daily_limit: int = 0


@super_router.post("/shops")
async def create_shop(body: ShopNew, _: dict = Depends(super_user)):
    key = body.key.strip().lower()
    if not KEY_RE.match(key) or key == DEFAULT:
        raise HTTPException(422, "Mã shop gồm 2-39 ký tự a-z, 0-9 và dấu gạch ngang, không dùng 'default'")
    secret, pw = secrets.token_urlsafe(32), secrets.token_urlsafe(9)
    async with async_session_maker() as s:
        if await s.get(Shop, key):
            raise HTTPException(409, "Mã shop này đã tồn tại")
        s.add(Shop(key=key, name=body.name.strip(), secret=secret, admin_hash=hash_password(pw)))
        await s.commit()
    try:
        await tenancy.save_config(key, domains=body.domains, daily_limit=body.daily_limit)
    except ValueError as e:
        raise HTTPException(422, str(e))  # shop exists already; the operator fixes the domains in the edit form
    shops._cache.pop(key, None)
    return {"key": key, "secret": secret, "admin_password": pw}  # shown once


class ShopEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    domains: str | None = None
    daily_limit: int | None = None
    active: bool | None = None


@super_router.put("/shops/{key}")
async def edit_shop(key: str, body: ShopEdit, _: dict = Depends(super_user)):
    if key != DEFAULT:
        async with async_session_maker() as s:
            row = await s.get(Shop, key)
            if not row:
                raise HTTPException(404, "Không có shop này")
            if body.name:
                row.name = body.name.strip()
                s.add(row)
                await s.commit()
        shops._cache.pop(key, None)
    try:
        await tenancy.save_config(key, domains=body.domains, daily_limit=body.daily_limit, active=body.active)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


class Rotate(BaseModel):
    what: str = Field(pattern="^(password|secret)$")


@super_router.post("/shops/{key}/rotate")
async def rotate(key: str, body: Rotate, _: dict = Depends(super_user)):
    """New admin password (customer's own login) or new token secret (their website backend must then be updated)."""
    if key == DEFAULT:
        raise HTTPException(422, "Shop 'default' lấy từ file .env")
    new = secrets.token_urlsafe(32 if body.what == "secret" else 9)
    async with async_session_maker() as s:
        row = await s.get(Shop, key)
        if not row:
            raise HTTPException(404, "Không có shop này")
        if body.what == "secret":
            row.secret = new
        else:
            row.admin_hash = hash_password(new)
        s.add(row)
        await s.commit()
    shops._cache.pop(key, None)
    return {body.what: new}  # shown once
