"""Two shops must never see each other's data. Run from backend/:  .venv/Scripts/python -m pytest tests/test_multishop.py -q
(throwaway SQLite DB + knowledge dir; needs no LLM)."""
import asyncio, os, sys, tempfile
from pathlib import Path

tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite+aiosqlite:///{tmp}/t.db", KNOWLEDGE_DIR=f"{tmp}/k",
                  CHAT_JWT_SECRET="default-secret", ADMIN_PASSWORD="adminpw", DEBUG="False", ALLOW_DEV_LOGIN="False")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from core import auth, shops
import db.models.integrations  # noqa: F401 register tables for the setup below
from db.database import async_session_maker, create_db_and_tables
from db.models.shop import Product, Shop, ShopOrder
from ai.tools.shop_tools import get_product, get_my_orders, search_policy, search_products
from ai.rag import policy_search


def run(c):
    return asyncio.run(c)


async def _setup():
    await create_db_and_tables()
    async with async_session_maker() as s:
        s.add(Shop(key="sa", name="Shop A", secret="secret-a", admin_hash=shops.hash_password("pw-a")))
        s.add(Product(shop_id="sa", sku="X1", name="Ao A", category="ao", price=100, stock=3, search_text="ao a"))
        s.add(Product(shop_id="sb", sku="X1", name="Ao B", category="ao", price=200, stock=0, search_text="ao b"))
        s.add(ShopOrder(shop_id="sa", customer_id=1, code="O1", items="x", total=1, status="packing", order_date="d", shipping_address="a"))
        await s.commit()
    for shop, txt in (("sa", "Giao hang shop A mat 1 ngay"), ("sb", "Giao hang shop B mat 9 ngay")):
        d = policy_search.shop_dir(shop); d.mkdir(parents=True, exist_ok=True); (d / "p.md").write_text(txt, encoding="utf-8")


run(_setup())
cfg = lambda shop: {"configurable": {"shop": shop, "user_id": 1}}


def test_products_isolated():
    assert run(get_product.ainvoke({"sku": "X1"}, config=cfg("sa")))["price_vnd"] == 100
    assert run(get_product.ainvoke({"sku": "X1"}, config=cfg("sb")))["price_vnd"] == 200
    assert run(search_products.ainvoke({"query": "ao a"}, config=cfg("sb")))  # b only ever sees its own rows


def test_orders_isolated():
    assert isinstance(run(get_my_orders.ainvoke({}, config=cfg("sa"))), list)
    assert "message" in run(get_my_orders.ainvoke({}, config=cfg("sb")))  # same customer id, other shop


def test_policy_isolated():
    assert "1 ngay" in str(run(search_policy.ainvoke({"query": "giao hang"}, config=cfg("sa"))))
    assert "9 ngay" in str(run(search_policy.ainvoke({"query": "giao hang"}, config=cfg("sb"))))


def test_token_uses_shop_secret():
    tok = auth.make_token({"sub": 1, "shop": "sa"}, secret="secret-a")
    assert run(auth.current_user(f"Bearer {tok}"))["shop"] == "sa"
    for bad in (auth.make_token({"sub": 1, "shop": "sa"}, secret="secret-b"),   # wrong secret
                auth.make_token({"sub": 1, "shop": "sa"}),                        # default secret claiming shop a
                auth.make_token({"sub": 1, "shop": "../x"}, secret="secret-a"),  # bad key
                auth.make_token({"sub": 1, "shop": "nope"})):                    # unknown shop
        with pytest.raises(HTTPException):
            run(auth.current_user(f"Bearer {bad}"))
    assert run(auth.current_user(f"Bearer {auth.make_token({'sub': 1})}"))["shop"] == "default"  # legacy token


def test_admin_login_per_shop():
    from api.admin_routes import AdminLogin, admin_login
    assert run(admin_login(AdminLogin(shop="sa", password="pw-a")))["token"]
    for shop, pw in (("sa", "adminpw"), ("default", "pw-a"), ("zzz", "pw-a")):
        with pytest.raises(HTTPException):
            run(admin_login(AdminLogin(shop=shop, password=pw)))
    assert run(admin_login(AdminLogin(password="adminpw")))["token"]  # legacy single-shop login


# ---- phase 2: uploads ----
def _docx_bytes(paragraphs, rows=()):
    import io, zipfile
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    style = '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>'
    body = "".join(f"<w:p>{style if h else ''}<w:r><w:t>{t}</w:t></w:r></w:p>" for h, t in paragraphs)
    tbl = "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in r) + "</w:tr>" for r in rows) + "</w:tbl>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{body}{tbl}</w:body></w:document>")
    return buf.getvalue()


def test_docx_to_text_keeps_headings_and_tables():
    from core.docs import to_text
    t = to_text("a.docx", _docx_bytes([(True, "Doi tra"), (False, "Doi trong 7 ngay")], [("Ao", "159000")]))
    assert "# Doi tra" in t and "Doi trong 7 ngay" in t and "Ao | 159000" in t
    for bad in (("a.exe", b"x"), ("a.docx", b"not a zip"), ("a.txt", b"  ")):
        with pytest.raises(ValueError):
            to_text(*bad)


class _Up:  # minimal UploadFile stand-in
    def __init__(self, filename, data): self.filename, self._d = filename, data
    async def read(self, n=-1): return self._d


def test_docx_upload_outranks_and_is_per_shop():
    from api.admin_routes import delete_knowledge, list_knowledge, upload_knowledge
    adm_a, adm_b = {"shop": "sa"}, {"shop": "sb"}
    kb = policy_search.shop_dir("sa")
    (kb / "cu.md").write_text("Doi tra trong 3 ngay", encoding="utf-8")
    run(upload_knowledge(_Up("moi.docx", _docx_bytes([(False, "Doi tra trong 30 ngay")])), adm_a))
    top = policy_search.search("doi tra", shop="sa")[0]
    assert top["source"] == "moi.docx" and "30 ngay" in top["text"]  # docx beats the older md on the same topic
    assert all(f["name"] != "moi.docx" for f in run(list_knowledge(adm_b)))  # other shop does not see it
    run(upload_knowledge(_Up("../../evil.md", b"x"), adm_a))  # path traversal is cut to the bare name
    assert (kb / "evil.md").exists() and not (kb.parent.parent / "evil.md").exists()
    with pytest.raises(HTTPException):
        run(upload_knowledge(_Up(".hidden.md", b"x"), adm_a))
    run(delete_knowledge("moi.docx.md", adm_a))
    assert policy_search.search("doi tra", shop="sa")[0]["source"] == "cu.md"


def test_product_csv_import_is_atomic():
    from core.catalog import import_products
    good = "sku,name,category,price,stock,description,url\nz1,Ao Z,ao,100.000,5,mo ta,http://x\n"
    assert run(import_products("sb", good)) == 1
    for bad in (good.replace("100.000", "abc"), good + "Z1,Dup,ao,1,1,d,u\n", "sku,name\nz,y\n"):
        with pytest.raises(ValueError):
            run(import_products("sb", bad))
    row = run(get_product.ainvoke({"sku": "Z1"}, config=cfg("sb")))
    assert row["price_vnd"] == 100000  # failed imports left the good catalog intact


# ---- phase 4: needs confirmation ----
def test_amount_parsing():
    from core.clarify import amounts
    assert amounts("Ao thun gia 159.000d") == {159000}
    assert amounts("Ao 159k, sale 129,000 VND") == {159000, 129000}
    assert amounts("Cap nhat nam 2026, size 30, 3 cai") == set()  # years, sizes, counts are not prices
    assert amounts("| Ao | 159000 |") == {159000}


def test_price_conflict_detection_and_queue():
    from api.admin_routes import list_clarifications, resolve_clarification, ResolveClar, upload_knowledge
    from core.clarify import find_price_conflicts, request_stock_check
    P = lambda sku, name, price: Product(shop_id="sc", sku=sku, name=name, category="c", price=price, stock=1, search_text="")
    prods = [P("AT1", "Ao thun basic", 159000), P("AT2", "Ao thun basic cotton", 199000), P("QJ1", "Quan jean", 400000)]
    docs = {"gia.docx": "Ao thun basic | 149000\nAo thun basic cotton 199k\nQuan jean 400.000d\nAo thun basic va Quan jean 1.000.000d\nAT1 ghi chu"}
    got = find_price_conflicts(prods, docs)
    assert [(c["sku"], c["other"]) for c in got] == [("AT1", 149000)]  # not the longer name, not matching prices, not the 2-product line

    async def go():
        async with async_session_maker() as s:
            s.add_all(prods); await s.commit()
        up = lambda t: upload_knowledge(_Up("gia.docx", _docx_bytes([(False, t)])), {"shop": "sc"})
        assert (await up("Ao thun basic: 149.000d"))["flagged"] == 1
        assert (await up("Ao thun basic: 149.000d"))["flagged"] == 0           # same conflict is not re-queued
        [item] = await list_clarifications("open", {"shop": "sc"})
        assert (item["catalog"], item["other"]) == (159000, 149000)
        assert await list_clarifications("open", {"shop": "sa"}) == []           # other shop never sees it
        await resolve_clarification(item["id"], ResolveClar(action="use_other"), {"shop": "sc"})
        async with async_session_maker() as s:
            assert (await s.execute(select(Product.price).where(Product.shop_id == "sc", Product.sku == "AT1"))).scalar() == 149000
        assert (await up("Ao thun basic: 149.000d"))["flagged"] == 0           # now consistent
        assert await request_stock_check("sc", "QJ1") is True
        assert await request_stock_check("sc", "QJ1") is False                  # one open ask per product
        [st] = await list_clarifications("open", {"shop": "sc"})
        await resolve_clarification(st["id"], ResolveClar(action="set", value=7), {"shop": "sc"})
    run(go())


def test_unverified_stock_hides_numbers(monkeypatch):
    from datetime import datetime, timedelta
    from core.config import settings
    from ai.tools.shop_tools import _product
    p = Product(shop_id="sa", sku="S", name="n", category="c", price=1, stock=5, search_text="", edit_time=datetime.now() - timedelta(hours=100))
    assert _product(p)["stock"] == 5                     # check off by default
    monkeypatch.setattr(settings, "STOCK_FRESH_HOURS", 72)
    d = _product(p)
    assert d["stock_status"] == "unverified" and "stock" not in d and "in_stock" not in d
    p.edit_time = datetime.now()
    assert _product(p)["in_stock"] is True
