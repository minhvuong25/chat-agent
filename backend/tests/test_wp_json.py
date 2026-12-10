from tests.test_multishop import run  # sets up the throwaway DB and sys.path
import asyncio, httpx
from core import webcrawl

def test_wp_json_posts(monkeypatch):
    data = [{"link": "https://x.vn/a", "title": {"rendered": "Bài A"},
             "content": {"rendered": "<p>Ship 2 ngày</p>"}}]
    async def fake(client, url):
        assert "/wp-json/wp/v2/posts" in url
        return httpx.Response(200, json=data)
    monkeypatch.setattr(webcrawl, "fetch", fake)
    md, n = run(webcrawl.crawl("https://x.vn/wp-json/wp/v2/posts", httpx.AsyncClient()))
    assert n == 1 and "Bài A" in md and "Ship 2 ngày" in md


def test_homepage_autodetects_wp_json(monkeypatch):
    async def fake(client, url):
        if "/wp-json/wp/v2/posts" in url:
            return httpx.Response(200, json=[{"link": "https://x.vn/a", "title": {"rendered": "A"},
                                              "content": {"rendered": "<p>Đổi trả 7 ngày</p>"}}])
        return httpx.Response(200, json=[])
    monkeypatch.setattr(webcrawl, "fetch", fake)
    md, n = run(webcrawl.crawl("https://x.vn/", httpx.AsyncClient()))
    assert n == 1 and "Đổi trả 7 ngày" in md


def test_followups():
    from tests.test_security_http import client  # noqa: F401  (imports main)
    from api.chat_routes import _followups
    assert _followups({"search_products"}, "Sản phẩm này còn hàng không?", False)[0] == "Phí ship và thời gian giao hàng?"
    assert _followups({"search_policy"}, "x", True) == ["Liên hệ nhân viên hỗ trợ"]
    assert _followups(set(), "x", False) == []
    assert "Chính sách đổi trả và bảo hành?" not in _followups({"search_policy"}, "Chinh sach doi tra the nao?", False)


def test_starter_questions_from_crawl():
    from core import tenancy, webcrawl
    run(webcrawl.starter_questions("sx", "# Bảng giá điện mặt trời\n\nx\n# Bảo hành thiết bị\n"))
    assert run(tenancy.get_config("sx")).suggestions == ["Cho tôi hỏi về: Bảng giá điện mặt trời", "Cho tôi hỏi về: Bảo hành thiết bị"]
    run(webcrawl.starter_questions("sx", "# Trang khác hoàn toàn\n"))  # owner/previous chips are kept
    assert len(run(tenancy.get_config("sx")).suggestions) == 2
