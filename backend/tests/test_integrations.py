"""Web sources and platform connectors (no real network: DNS and HTTP are faked).
Run from backend/:  uv run --no-sync --with pytest python -m pytest tests -q"""
import httpx
import pytest
from sqlalchemy import select

from tests.test_multishop import run, async_session_maker, Product, policy_search  # also sets up the throwaway DB


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    import ipaddress, socket

    def gai(host, port, *a, **k):
        try:
            ip = str(ipaddress.ip_address(host))
        except ValueError:
            ip = "127.0.0.1" if host == "localhost" else "93.184.216.34"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    monkeypatch.setattr(socket, "getaddrinfo", gai)


def test_ssrf_guard():
    from core.netsafe import assert_public_url as ok
    assert ok("https://shop.vn/x")
    for bad in ("http://localhost/", "http://127.0.0.1:8000/", "http://169.254.169.254/latest", "http://10.0.0.5/",
                "ftp://shop.vn/", "https://user:pw@shop.vn/", "file:///etc/passwd", "http://[::1]/"):
        with pytest.raises(ValueError):
            ok(bad)
    with pytest.raises(ValueError):
        ok("http://shop.vn", https_only=True)


def test_redirect_to_internal_is_blocked():
    from core.netsafe import fetch

    def h(req):
        return httpx.Response(302, headers={"location": "http://169.254.169.254/"}) if req.url.host == "shop.vn" else httpx.Response(200, text="secret")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(h)) as c:
            await fetch(c, "https://shop.vn/")

    with pytest.raises(ValueError):
        run(go())


PAGE = """<html><head><title>Ao thun basic</title><script type="application/ld+json">
{"@context":"https://schema.org","@graph":[{"@type":"Product","name":"Ao thun basic","sku":"AT1",
"offers":{"@type":"Offer","price":"90000","priceCurrency":"VND"}}]}</script></head>
<body><nav>MENU NAV</nav><h1>Ao thun basic</h1><p>Chat lieu cotton mem.</p><script>var x=1</script><footer>FOOTER</footer></body></html>"""


def test_html_to_text_strips_chrome_and_reads_json_ld():
    from core.webcrawl import html_to_text
    title, text, prices = html_to_text(PAGE)
    assert title == "Ao thun basic" and "# Ao thun basic" in text and "cotton mem" in text
    assert "MENU" not in text and "FOOTER" not in text and "var x" not in text
    assert prices == ["Ao thun basic (AT1) | 90000đ"]


def test_web_source_refresh_feeds_knowledge_and_price_check():
    from api.admin_routes import list_clarifications
    from core import webcrawl
    from db.models.integrations import WebSource
    sitemap = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://shop.vn/p1</loc></url>'
               '<url><loc>https://evil.com/p2</loc></url></urlset>')

    def h(req):
        u = str(req.url)
        if u.endswith("sitemap.xml"):
            return httpx.Response(200, text=sitemap, headers={"content-type": "application/xml"})
        if u == "https://shop.vn/p1":
            return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})
        return httpx.Response(404)

    async def go():
        async with async_session_maker() as s:
            s.add(Product(shop_id="sw", sku="AT1", name="Ao thun basic", category="c", price=100000, stock=1, search_text="ao thun basic"))
            s.add(WebSource(id="w1" * 10, shop_id="sw", url="https://shop.vn/sitemap.xml"))
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.MockTransport(h)) as c:
            return await webcrawl.refresh("sw", "w1" * 10, c), await list_clarifications("open", {"shop": "sw"})

    src, items = run(go())
    assert (src.status, src.pages) == ("ok", 1)  # the off-site sitemap entry was ignored
    assert policy_search.search("cotton mem", shop="sw")[0]["source"] == "web: shop.vn"
    assert [(i["sku"], i["catalog"], i["other"]) for i in items] == [("AT1", 100000, 90000)]  # web price vs product list
    assert policy_search.search("cotton", shop="sa") == []  # other shop never sees it


SHOPIFY = [
    {"id": 1, "title": "Ao", "handle": "ao", "product_type": "Thoi trang", "body_html": "<p>Mem</p>",
     "variants": [{"id": 11, "title": "M", "sku": "AO-M", "price": "159000.00", "inventory_management": "shopify", "inventory_quantity": 4},
                  {"id": 12, "title": "L", "sku": "", "price": "159000.00", "inventory_management": None, "inventory_quantity": 0}]},
    {"id": 2, "title": "Non", "handle": "non",
     "variants": [{"id": 21, "title": "Default Title", "sku": "NON", "price": "50000", "inventory_management": "shopify", "inventory_quantity": -3}]},
]


def _sync(platform, base, creds, handler):
    from api.admin_routes import get_connector
    from core import connectors
    from db.models.integrations import ShopConnector

    async def go():
        async with async_session_maker() as s:
            await s.merge(ShopConnector(shop_id="sx", platform=platform, base_url=base, secret_enc=connectors.encrypt(creds)))
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            n = await connectors.sync("sx", c)
        conn = await get_connector({"shop": "sx"})
        async with async_session_maker() as s:
            prods = (await s.execute(select(Product).where(Product.shop_id == "sx").order_by(Product.sku))).scalars().all()
        return n, conn, prods

    return run(go())


def test_shopify_variants_stock_and_pagination():
    calls = []
    nxt = '<https://s.myshopify.com/admin/api/2024-10/products.json?page_info=2>; rel="next"'

    def h(req):
        calls.append(str(req.url))
        assert req.headers["x-shopify-access-token"] == "tok"
        if "page_info" not in str(req.url):
            return httpx.Response(200, json={"products": SHOPIFY[:1]}, headers={"link": nxt})
        return httpx.Response(200, json={"products": SHOPIFY[1:]})

    n, conn, prods = _sync("shopify", "https://s.myshopify.com", {"token": "tok"}, h)
    assert n == 3 and len(calls) == 2
    by = {p.sku: p for p in prods}
    assert by["AO-M"].stock == 4 and by["AO-M"].name == "Ao (M)" and by["AO-M"].price == 159000
    assert by["1-12"].stock == -1  # inventory not tracked -> available, quantity unknown
    assert by["NON"].stock == 0 and by["NON"].name == "Non"  # negative tracked quantity -> 0
    assert "secret" not in str(conn) and conn["last_status"] == "ok" and conn["last_count"] == 3
    from ai.tools.shop_tools import _product
    d = _product(by["1-12"])
    assert d["in_stock"] is True and "stock" not in d


def test_woocommerce():
    def h(req):
        assert req.headers["authorization"].startswith("Basic ")
        return httpx.Response(200, json=[
            {"id": 5, "sku": "W1", "name": "Binh", "price": "219000", "stock_quantity": 9, "stock_status": "instock",
             "categories": [{"name": "Gia dung"}], "short_description": "<b>Tot</b>", "permalink": "https://w.vn/binh", "images": [{"src": "https://w.vn/i.jpg"}]},
            {"id": 6, "sku": "", "name": "Coc", "price": "10000", "stock_quantity": None, "stock_status": "outofstock",
             "categories": [], "description": "", "permalink": "", "images": []}])

    n, _, prods = _sync("woocommerce", "https://w.vn", {"key": "ck", "secret": "cs"}, h)
    by = {p.sku: p for p in prods}
    assert n == 2 and by["W1"].stock == 9 and by["W1"].description == "Tot" and by["WC6"].stock == 0


def test_haravan_sapo_and_bad_credentials():
    seen = {}

    def h(req):
        seen[req.url.host] = req.headers["authorization"][:6]
        return httpx.Response(200, json={"products": [{"id": 1, "title": "A", "handle": "a", "variants": [
            {"id": 2, "title": "Default Title", "sku": "A", "price": "1000", "inventory_management": "haravan", "inventory_quantity": 2}]}]})

    assert _sync("haravan", "https://h.vn", {"token": "t"}, h)[0] == 1 and seen["apis.haravan.com"] == "Bearer"
    assert _sync("sapo", "https://s.mysapo.net", {"key": "k", "secret": "s"}, h)[0] == 1 and seen["s.mysapo.net"] == "Basic "
    n, conn, prods = _sync("shopify", "https://s.myshopify.com", {"token": "bad"}, lambda r: httpx.Response(401))
    assert n == -1 and "từ chối" in conn["last_status"] and len(prods) == 1  # a failed sync keeps the old catalog


def test_credentials_encrypted_and_base_url_validated():
    from core import connectors
    blob = connectors.encrypt({"token": "super-secret-token"})
    assert "super-secret" not in blob and connectors.decrypt(blob) == {"token": "super-secret-token"}
    assert connectors.normalize_base("My-Shop.myshopify.com/admin?x=1") == "https://My-Shop.myshopify.com"
    for bad in ("http://localhost", "https://127.0.0.1", "https://169.254.169.254"):
        with pytest.raises(ValueError):
            connectors.normalize_base(bad)


WC_EXPORT = (
    'ID,Type,SKU,Name,Published,"Regular price","Sale price",Stock,"In stock?",Categories,"Short description",Images\n'
    '1,simple,BDN-110,"Bo chuyen doi 110VDC",1,3300000,,,1,"Nguon > Bo doi nguon, Khac","<p>Cong suat <b>lon</b></p>",https://x.vn/a.jpg\n'
    '2,simple,,"Bo doi nguon 36VDC",1,3800000.00,3500000,12,1,Nguon,,\n'
    '3,simple,HET-1,"Het hang",1,100000,,,0,Nguon,,\n'
    '4,simple,NHAP-1,"Ban nhap",0,100000,,5,1,Nguon,,\n'
    '5,variation,V1,"",1,100000,,5,1,,,\n')


def test_woocommerce_export_csv_is_accepted():
    from core.catalog import import_products
    n = run(import_products("swc", WC_EXPORT))
    assert n == 3  # draft and variation rows are skipped

    async def rows():
        async with async_session_maker() as s:
            return {p.sku: p for p in (await s.execute(select(Product).where(Product.shop_id == "swc"))).scalars().all()}
    by = run(rows())
    assert by["BDN-110"].price == 3300000 and by["BDN-110"].stock == -1 and by["BDN-110"].category == "Bo doi nguon"
    assert by["BDN-110"].description == "Cong suat lon"
    assert by["WC2"].price == 3500000 and by["WC2"].stock == 12  # sale price wins, '3800000.00' parsed safely, SKU made from ID
    assert by["HET-1"].stock == 0
    with pytest.raises(ValueError):  # plain CSV may not smuggle in the -1 sentinel
        run(import_products("swc", "sku,name,category,price,stock,description,url\nA,B,c,1,-1,d,u\n"))
