"""Outbound-request safety for URLs a shop owner types in (web sources, store domains): public http(s) hosts only,
so the server cannot be pointed at localhost, the cloud metadata address or the internal network (SSRF).

ponytail: the DNS answer is checked here and httpx resolves again when connecting (rebinding window); pin the IP
or use an egress proxy if the server sits next to sensitive internal services.
"""
import ipaddress, socket
from urllib.parse import urlparse

import httpx

MAX_BYTES = 1_000_000
UA = "ShopChatBot/1.0 (+shop assistant knowledge sync)"


def assert_public_url(url: str, https_only: bool = False) -> str:
    u = urlparse(url.strip())
    if u.scheme not in (("https",) if https_only else ("http", "https")) or not u.hostname:
        raise ValueError("URL phải bắt đầu bằng " + ("https://" if https_only else "http:// hoặc https://"))
    if u.username or u.password:
        raise ValueError("URL không được chứa tài khoản")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError(f"Không tìm thấy tên miền {u.hostname}")
    for *_, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0].split("%")[0])
        if not ip.is_global:
            raise ValueError("Địa chỉ nội bộ không được phép")
    return url.strip()


async def fetch(client: httpx.AsyncClient, url: str, *, headers: dict | None = None, auth=None, params=None,
                https_only: bool = False, max_redirects: int = 3) -> httpx.Response:
    """GET with a size cap and every redirect re-validated. Returns a response whose .content is capped at MAX_BYTES."""
    for _ in range(max_redirects + 1):
        assert_public_url(url, https_only)
        async with client.stream("GET", url, headers={"User-Agent": UA, **(headers or {})}, auth=auth, params=params,
                                 follow_redirects=False, timeout=15) as r:
            if r.is_redirect and r.headers.get("location"):
                url = str(r.url.join(r.headers["location"]))
                params = None
                continue
            body = b""
            async for chunk in r.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ValueError("Trang quá lớn (> 1 MB)")
            r._content = body  # noqa: SLF001 - give callers the normal .content/.text/.json() API
            return r
    raise ValueError("Quá nhiều lần chuyển hướng")
