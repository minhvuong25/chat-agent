"""In-memory sliding-window rate limits (FastAPI dependencies).

ponytail: counters live in this process, so they reset on restart and are per instance. Move to Redis if you run
more than one worker/instance. Behind a reverse proxy request.client.host is the proxy's address unless uvicorn is
started with --proxy-headers and --forwarded-allow-ips (see docker-compose).
"""
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request

from core.auth import current_user

_hits: dict[str, deque] = defaultdict(deque)


def _check(key: str, limit: int, window: int) -> None:
    now = time.monotonic()
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        retry = int(window - (now - q[0])) + 1
        raise HTTPException(
            429, detail=f"Bạn gửi quá nhiều yêu cầu. Vui lòng thử lại sau {retry} giây." if retry < 120
            else "Bạn đã dùng hết số lượt cho hôm nay. Vui lòng quay lại sau.",
            headers={"Retry-After": str(retry)})
    q.append(now)
    if len(_hits) > 20000:  # keep memory bounded
        for k in [k for k, v in _hits.items() if not v]:
            del _hits[k]


def per_user(name: str, limit: int, window: int):
    async def dep(user: dict = Depends(current_user)):
        _check(f"{name}:{user['shop']}:u{user['sub']}", limit, window)
    return dep


def per_ip(name: str, limit: int, window: int):
    async def dep(request: Request):
        _check(f"{name}:ip:{request.client.host if request.client else '?'}", limit, window)
    return dep
