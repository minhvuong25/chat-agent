import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from core.auth import make_token
from core.config import settings
from core.shops import get_shop
from core.ratelimit import per_ip
from db.database import async_session_maker
from db.models.shop import Customer

auth_router = APIRouter(prefix="/auth", tags=["auth"])


class DevLogin(BaseModel):
    code: str
    shop: str = "default"


class Guest(BaseModel):
    shop: str = "default"


@auth_router.post("/guest", dependencies=[Depends(per_ip("guest", settings.GUEST_PER_IP_HOUR, 3600))])
async def guest(body: Guest):
    """Anonymous visitor: a random id that matches no Customer, so profile/order tools return nothing."""
    shop = None if body.shop.startswith("_") else await get_shop(body.shop)  # "_super" is not a tenant
    if not settings.ALLOW_GUEST or not shop:
        raise HTTPException(403, "Guest chat is disabled")
    uid = secrets.randbelow(2**47)
    return {"token": make_token({"sub": uid, "name": "", "shop": shop.key, "guest": True}, secret=shop.secret), "user": {"id": uid, "name": ""}}


@auth_router.post("/dev-login", dependencies=[Depends(per_ip("login", settings.LOGIN_RATE_PER_MIN, 60))])
async def dev_login(body: DevLogin):
    """DEMO ONLY: log in by customer code (e.g. KH001). Disabled unless ALLOW_DEV_LOGIN=True.
    In production the website's backend mints the token after a real login."""
    if not settings.ALLOW_DEV_LOGIN:
        raise HTTPException(404, "Not found")
    async with async_session_maker() as s:
        emp = (await s.execute(select(Customer).where(Customer.shop_id == body.shop, Customer.code == body.code.strip().upper()))).scalars().first()
    if not emp:
        raise HTTPException(401, "Unknown customer code")
    shop = await get_shop(body.shop)
    return {"token": make_token({"sub": emp.id, "name": emp.name, "shop": body.shop}, secret=shop.secret if shop else None), "user": {"id": emp.id, "name": emp.name}}
