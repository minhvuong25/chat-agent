"""Signed-token auth (HS256 JWT, stdlib only).

The website's own backend mints the token after its normal login, signed with the shared
CHAT_JWT_SECRET, e.g. claims {"sub": <employee id>, "name": "..."}; any JWT library works.
"""
import base64, hashlib, hmac, json, time

from fastapi import Depends, Header, HTTPException

from core.config import settings
from core.shops import DEFAULT, SUPER, get_shop


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _sig(signing_input: str, secret: str | None) -> str:
    if not secret:
        raise HTTPException(500, "CHAT_JWT_SECRET is not configured")
    return _b64(hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest())


def make_token(claims: dict, ttl: int = 86400, secret: str | None = None) -> str:
    """`secret` is the shop's own secret; claims should carry "shop" (absent = 'default')."""
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps({**claims, "exp": int(time.time()) + ttl}).encode())
    return f"{head}.{body}.{_sig(f'{head}.{body}', secret or settings.CHAT_JWT_SECRET)}"


async def current_user(authorization: str = Header(default="")) -> dict:
    """FastAPI dependency: returns the verified claims (with "shop" always set) or raises 401.
    The unverified "shop" claim only picks WHICH secret to verify with; a forged one fails the signature."""
    try:
        head, body, sig = authorization.removeprefix("Bearer ").split(".")
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        shop = await get_shop(str(claims.get("shop") or DEFAULT))
        if not shop or not hmac.compare_digest(sig, _sig(f"{head}.{body}", shop.secret)):
            raise ValueError("bad signature or unknown shop")
        if claims["exp"] < time.time() or "sub" not in claims:
            raise ValueError("expired")
        claims["shop"], claims["shop_name"] = shop.key, shop.name
        return claims
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(401, "Invalid or missing token")


def thread_key(user: dict, thread_id: str) -> str:
    """Conversation id namespaced by shop and customer, so ids never collide across shops or customers."""
    return f"{user['shop']}:{user['sub']}:{thread_id}"


async def super_user(user: dict = Depends(current_user)) -> dict:
    """FastAPI dependency: only tokens minted by /super/login (signed with the operator key) pass."""
    if user.get("role") != "super" or user.get("shop") != SUPER:
        raise HTTPException(403, "Operator only")
    return user


async def admin_user(user: dict = Depends(current_user)) -> dict:
    """FastAPI dependency: only tokens minted by /admin/login carry role=admin."""
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    return user
