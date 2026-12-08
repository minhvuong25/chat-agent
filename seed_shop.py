"""Load shop data (run from the backend/ folder; the SQLite path is relative).

  python ../seed_shop.py          -> (re)import resource/products.csv
  python ../seed_shop.py --demo   -> also create demo customers + orders
  add  --shop KEY  to load into that shop (default: "default"); --csv FILE to use another csv
"""
import asyncio, csv, datetime, sys
from pathlib import Path

sys.path.insert(0, "app")
from sqlalchemy import delete
from sqlmodel import SQLModel
import db.models.integrations, db.models.clarify, db.models.chat_log, db.models.handoff  # noqa: F401 register tables
from db.database import create_db_and_tables, async_session_maker
from db.models.shop import Customer, Product, ShopOrder
from core.catalog import import_products

NOW = datetime.datetime.now()
def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


SHOP = _arg("--shop", "default")
CSV = Path(_arg("--csv", "resource/products.csv"))

CUSTOMERS = [
    (1, "KH001", "Nguyễn Thị Mai", "0912000001", "mai.nguyen@example.com", "12 Lê Lợi, Quận 1, TP.HCM"),
    (2, "KH002", "Trần Quốc Bảo", "0912000002", "bao.tran@example.com", "45 Trần Phú, Hải Châu, Đà Nẵng"),
    (3, "KH003", "Lê Hoài Thu", "0912000003", "thu.le@example.com", "8 Kim Mã, Ba Đình, Hà Nội"),
]
ORDERS = [  # customer_id, code, items, total, status, date, tracking
    (1, "DH2001", "2 x Áo thun basic cotton (M, trắng); 1 x Quần jean slim fit (30)", 817000, "delivered", "2026-10-12", "GHN123456"),
    (1, "DH2002", "1 x Giày sneaker trắng (38)", 690000, "shipping", "2026-11-27", "GHN778899"),
    (1, "DH2003", "1 x Bình giữ nhiệt inox 500ml", 219000, "packing", "2026-11-30", ""),
    (2, "DH2004", "1 x Balo laptop chống nước 15.6 inch", 459000, "delivered", "2026-11-02", "GHN445566"),
    (3, "DH2005", "3 x Cáp sạc nhanh USB-C 1m", 267000, "cancelled", "2026-11-15", ""),
]


async def main():
    await create_db_and_tables()  # creates missing tables and adds new columns to old ones
    n = await import_products(SHOP, CSV.read_text(encoding="utf-8-sig"))
    async with async_session_maker() as s:
        if "--demo" in sys.argv:
            await s.execute(delete(Customer).where(Customer.shop_id == SHOP))
            await s.execute(delete(ShopOrder).where(ShopOrder.shop_id == SHOP))
            made = {}
            for i, code, cname, ph, em, ad in CUSTOMERS:
                made[i] = Customer(shop_id=SHOP, code=code, name=cname, phone=ph, email=em, address=ad, create_time=NOW, edit_time=NOW)
                s.add(made[i])
            await s.flush()  # ids are autoincrement, so orders must use the real ids
            for cid, code, items, total, st, d, tr in ORDERS:
                addr = next(c[5] for c in CUSTOMERS if c[0] == cid)
                s.add(ShopOrder(shop_id=SHOP, customer_id=made[cid].id, code=code, items=items, total=total, status=st,
                                order_date=d, shipping_address=addr, tracking=tr, create_time=NOW, edit_time=NOW))
        await s.commit()
    print(n, "products loaded from", CSV, "(+ demo customers/orders)" if "--demo" in sys.argv else "")


asyncio.run(main())
