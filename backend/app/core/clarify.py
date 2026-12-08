"""Things the owner must confirm. Detection is deliberately conservative: a missed conflict is only a gap, a wrong one
trains the owner to ignore the queue.

ponytail: price detection is a line heuristic (product SKU/name + an amount on the same line). Good for price lists and
tables; free prose with several products on one line is skipped, not guessed.
"""
import re
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from ai.rag import policy_search as kb
from core.config import settings
from core.notify import notify_staff
from db.database import async_session_maker
from db.models.clarify import Clarification
from db.models.shop import Product
from utils.text import fold

# 159.000 | 159,000đ | 159k | 159 nghin | 159000 (5+ digits, so years like 2026 are ignored)
_AMOUNT = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(k|nghìn|nghin|ngàn|ngan|đ|d|vnđ|vnd|₫)?(?![\w])", re.I)


def amounts(line: str) -> set[int]:
    out = set()
    for num, unit in _AMOUNT.findall(line):
        v = int(re.sub(r"[.,]", "", num))
        if unit and unit.lower() in ("k", "nghìn", "nghin", "ngàn", "ngan") and v < 10000:
            v *= 1000
        if v >= 10000 or (unit and v >= 1000):
            out.add(v)
    return out


def stock_is_fresh(p: Product) -> bool:
    """STOCK_FRESH_HOURS=0 turns the check off (every number is trusted)."""
    h = settings.STOCK_FRESH_HOURS
    return h <= 0 or (p.edit_time is not None and datetime.now() - p.edit_time < timedelta(hours=h))


def find_price_conflicts(products: list[Product], docs: dict[str, str]) -> list[dict]:
    """docs: {file name: text}. Returns [{sku, name, source, catalog, other, excerpt}]."""
    keyed = [(p, fold(p.name), p.sku.lower()) for p in products]
    found = {}
    for src, text in docs.items():
        for line in text.splitlines():
            f = fold(line)
            hit = [(p, n) for p, n, sku in keyed if (n and n in f) or re.search(rf"(?<![a-z0-9]){re.escape(sku)}(?![a-z0-9])", f)]
            hit = [(p, n) for p, n in hit if not any(n != m and n in m for _, m in hit)]  # "ao thun" inside "ao thun basic"
            nums = amounts(line)
            if len(hit) != 1 or not nums or hit[0][0].price in nums:
                continue
            p = hit[0][0]
            other = min(nums, key=lambda v: abs(v - p.price))  # the amount that looks like its price
            found.setdefault((p.sku, other), dict(sku=p.sku, name=p.name, source=src, catalog=p.price, other=other,
                                                  excerpt=line.strip()[:500]))
    return list(found.values())


def _docs(shop: str) -> dict[str, str]:
    d = kb.shop_dir(shop)
    files = [f for f in sorted(d.glob("*")) if f.is_file() and f.suffix in (".md", ".txt")] if d.exists() else []
    return {kb.display_name(f.name): f.read_text(encoding="utf-8-sig") for f in files}


async def scan_prices(shop: str) -> int:
    """Create queue items for new conflicts, auto-close items whose conflict is gone. Returns how many were created."""
    async with async_session_maker() as s:
        products = (await s.execute(select(Product).where(Product.shop_id == shop))).scalars().all()
        found = find_price_conflicts(products, _docs(shop))
        rows = (await s.execute(select(Clarification).where(Clarification.shop_id == shop, Clarification.kind == "price_mismatch"))).scalars().all()
        seen = {(r.sku, r.other_value) for r in rows}
        live = {(c["sku"], c["other"]) for c in found}
        now, new = datetime.now(), []
        for r in rows:
            if r.status == "open" and (r.sku, r.other_value) not in live:
                r.status, r.resolution, r.edit_time = "resolved", "tự đóng: không còn lệch", now
        for c in found:
            if (c["sku"], c["other"]) not in seen:  # also skips ones the owner already decided on
                new.append(Clarification(id=str(uuid4()), shop_id=shop, kind="price_mismatch", sku=c["sku"], product_name=c["name"],
                                         source=c["source"], catalog_value=c["catalog"], other_value=c["other"], excerpt=c["excerpt"],
                                         create_time=now, edit_time=now))
        s.add_all(new)
        await s.commit()
    if new:
        lines = [f"- {c.product_name}: danh sách {c.catalog_value:,}đ, {c.source} ghi {c.other_value:,}đ" for c in new[:10]]
        await notify_staff(f"[{shop}] {len(new)} giá sản phẩm lệch giữa các nguồn, cần xác nhận trong Admin > Cần xác nhận:\n" + "\n".join(lines), shop)
    return len(new)


async def request_stock_check(shop: str, ref: str) -> bool:
    """Called by the bot when it is not sure of a stock number. `ref` is a SKU, or a product name when the product is only
    described on the shop's website (not in the product list). One open item per product. True if newly created."""
    ref = " ".join(ref.split())[:200]
    if not ref:
        return False
    async with async_session_maker() as s:
        p = (await s.execute(select(Product).where(Product.shop_id == shop, Product.sku == ref.upper()))).scalars().first()
        sku, name, stock = (p.sku, p.name, p.stock) if p else ("", ref, 0)
        same = Clarification.sku == sku if p else Clarification.product_name == name
        if (await s.execute(select(Clarification.id).where(Clarification.shop_id == shop, Clarification.kind == "stock_check",
                                                           same, Clarification.status == "open"))).first():
            return False
        now = datetime.now()
        s.add(Clarification(id=str(uuid4()), shop_id=shop, kind="stock_check", sku=sku, product_name=name, catalog_value=stock,
                            source="khách hỏi tồn kho" if p else "khách hỏi tồn kho (sản phẩm chỉ có trên website)",
                            create_time=now, edit_time=now))
        await s.commit()
    await notify_staff(f"[{shop}] Khách hỏi tồn kho {name}{f' ({sku})' if sku else ''} nhưng chưa có số liệu đã xác nhận. "
                       "Vào Admin > Cần xác nhận để trả lời.", shop)
    return True
