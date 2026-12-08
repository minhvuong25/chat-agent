"""Replace one shop's product list (from a CSV upload or a platform connector)."""
import csv, io
from datetime import datetime

from sqlalchemy import delete

from db.database import async_session_maker
from db.models.shop import Product
from utils.text import fold

REQUIRED = ("sku", "name", "category", "price", "stock", "description", "url")


async def replace_products(shop: str, rows: list[dict]) -> int:
    """rows: dicts with sku,name,category,price,stock,description,url[,image]. All-or-nothing; stock -1 = untracked.
    Stamps edit_time = now, i.e. 'stock confirmed now'."""
    now, items, seen = datetime.now(), [], set()
    for r in rows:
        sku = str(r["sku"]).strip().upper()[:50]
        if sku in seen:  # platforms can repeat a SKU across variants; keep the first
            continue
        seen.add(sku)
        items.append(Product(shop_id=shop, sku=sku, name=str(r["name"])[:200], category=str(r["category"])[:100], price=r["price"],
                             stock=r["stock"], description=str(r["description"])[:2000], url=str(r["url"])[:300],
                             image=str(r.get("image") or "")[:300],
                             search_text=fold(f"{r['name']} {r['category']} {r['description']}"), create_time=now, edit_time=now))
    async with async_session_maker() as s:
        await s.execute(delete(Product).where(Product.shop_id == shop))
        s.add_all(items)
        await s.commit()
    return len(items)


def _from_woocommerce(rows: list[dict]) -> list[dict]:
    """WooCommerce's own export (Products > Export): published, non-variation rows -> our columns.
    Sale price wins when set. No tracked stock -> in stock = -1 (available, quantity unknown), out of stock = 0."""
    import re
    out = []
    for r in rows:
        if r.get("Published") not in ("1", 1) or (r.get("Type") or "").lower() == "variation" or not (r.get("Name") or "").strip():
            continue
        price = (r.get("Sale price") or "").strip() or (r.get("Regular price") or "").strip()
        stock = (r.get("Stock") or "").strip()
        if stock:
            stock = str(max(int(float(stock)), 0))
        else:
            stock = "-1" if (r.get("In stock?") or "1").strip() in ("1", "yes") else "0"
        cat = (r.get("Categories") or "").split(",")[0].split(">")[-1].strip()
        desc = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.get("Short description") or r.get("Description") or "")).strip()
        out.append({"sku": (r.get("SKU") or "").strip() or f"WC{r.get('ID', '')}", "name": r["Name"].strip(), "category": cat,
                    "price": str(int(round(float(price)))) if price else "0", "stock": stock, "description": desc,
                    "url": "", "image": (r.get("Images") or "").split(",")[0].strip()})
    return out


async def import_products(shop: str, csv_text: str) -> int:
    rows = list(csv.DictReader(io.StringIO(csv_text.lstrip("﻿"))))
    if not rows:
        raise ValueError("CSV trống")
    wc = "Regular price" in rows[0] and "SKU" in rows[0]  # file exported from WooCommerce itself
    if wc:
        rows = _from_woocommerce(rows)
        if not rows:
            raise ValueError("File WooCommerce không có sản phẩm đã đăng")
    missing = [c for c in REQUIRED if c not in rows[0]]
    if missing:
        raise ValueError(f"Thiếu cột: {', '.join(missing)}")
    clean, seen = [], set()
    for n, r in enumerate(rows, 2):  # line 1 is the header
        try:
            sku = r["sku"].strip().upper()
            if not sku or sku in seen:
                raise ValueError("SKU trống hoặc bị trùng")
            seen.add(sku)
            price, stock = int(str(r["price"]).replace(".", "").replace(",", "")), int(r["stock"])
            if price < 0 or stock < (-1 if wc else 0):  # -1 (untracked) only comes from the WooCommerce converter
                raise ValueError("giá/tồn kho âm")
        except (ValueError, TypeError, AttributeError) as e:
            raise ValueError(f"Dòng {n}: {e}")
        clean.append({**r, "sku": sku, "price": price, "stock": stock})
    return await replace_products(shop, clean)
