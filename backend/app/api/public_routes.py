"""What the website widget and the chat frame need to know about a shop before anyone is logged in.
Nothing secret here: names, colours and the websites that may embed the chat are visible to every visitor anyway."""
from fastapi import APIRouter, Depends, HTTPException

from core import tenancy
from core.ratelimit import per_ip
from core.shops import get_shop

public_router = APIRouter(prefix="/public", tags=["public"])

# ponytail: the Next.js server calls these on behalf of every visitor (widget brand, frame-ancestors), so the per-IP
# cap is generous and the Next side caches. Tighten it only if you call this straight from browsers.
_flood = Depends(per_ip("public", 600, 60))


async def _tenant(key: str):
    shop = None if key.startswith("_") else await get_shop(key)  # "_super" is the operator pseudo-shop, never a tenant
    if not shop:
        raise HTTPException(404, "Not found")
    return shop


@public_router.get("/shop/{key}", dependencies=[_flood])
async def shop_info(key: str):
    shop = await _tenant(key)
    c = await tenancy.get_config(shop.key)
    return {"name": shop.name, "bot_name": c.bot_name, "color": c.color, "greeting": c.greeting, "enabled": c.active,
            "suggestions": c.suggestions, "contacts": c.contacts}


@public_router.get("/shop/{key}/origins", dependencies=[_flood])
async def shop_origins(key: str):
    shop = await _tenant(key)
    return {"origins": (await tenancy.get_config(shop.key)).domains}
