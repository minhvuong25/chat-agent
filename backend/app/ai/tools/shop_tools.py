from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from sqlalchemy import or_
from sqlmodel import select

from ai.rag.policy_search import search as policy_search
from core.clarify import request_stock_check, stock_is_fresh
from db.database import async_session_maker
from db.models.shop import Customer, Product, ShopOrder
from utils.text import keywords, tokens


def _me(config: RunnableConfig) -> int:
    # identity comes from the verified login token, never from the model or the message
    return config["configurable"]["user_id"]


def _shop(config: RunnableConfig) -> str:
    return (config.get("configurable") or {}).get("shop", "default")


def _product(p: Product) -> dict:
    d = {"sku": p.sku, "name": p.name, "category": p.category, "price_vnd": p.price,
         "description": p.description, "url": p.url, "image": p.image}
    if stock_is_fresh(p):
        d.update(in_stock=p.stock != 0)
        if p.stock > 0:  # -1 = available but the platform does not track a quantity
            d["stock"] = p.stock
    else:  # never hand the model a number nobody vouches for
        d["stock_status"] = "unverified"
    return d


@tool
async def search_products(query: str, config: RunnableConfig, max_price: int | None = None) -> list | dict:
    """Search the shop catalog by keywords (name, category, use). max_price in VND is optional.
    Always use this for prices, stock and product details; never guess them."""
    toks = keywords(query)
    async with async_session_maker() as s:
        base = select(Product).where(Product.shop_id == _shop(config))
        if max_price:
            base = base.where(Product.price <= max_price)
        rows = []
        if toks:  # SQL finds candidates cheaply (substring); Python then judges real relevance
            rows = (await s.execute(base.where(or_(*[Product.search_text.contains(t) for t in toks])).limit(200))).scalars().all()
    # ponytail: score by whole-word overlap, fine for a few thousand products; use FTS/vector search beyond that
    scored = []
    for p in rows:
        words = set(tokens(p.search_text))
        hits = sum(t in words for t in toks)
        if hits / len(toks) >= 0.5:  # a lone shared word ("may" in "doi may") is not a match
            scored.append((hits, p))
    best = max((h for h, _ in scored), default=0)  # keep only the best-matching group ("ao thun" -> not the shirt)
    scored = [x for x in scored if x[0] == best]
    return [_product(p) for _, p in scored[:6]] or {"message": "no matching product"}


@tool
async def get_product(sku: str, config: RunnableConfig) -> dict:
    """Get one product by its SKU."""
    async with async_session_maker() as s:
        p = (await s.execute(select(Product).where(Product.shop_id == _shop(config), Product.sku == sku.strip().upper()))).scalars().first()
    return _product(p) if p else {"error": "product not found"}


@tool
async def ask_shop_to_confirm_stock(product: str, config: RunnableConfig) -> dict:
    """Use when the customer asks about availability or quantity of a product whose stock is not reliable: either it has
    stock_status "unverified" (pass its sku) or it was only found on the shop's web pages (pass its name).
    Notifies the shop owner to confirm. Afterwards tell the customer you are checking with the shop."""
    await request_stock_check(_shop(config), product)
    return {"status": "the shop owner has been asked to confirm the stock"}


@tool
async def search_policy(query: str, config: RunnableConfig) -> list | dict:
    """Look up shop policies and FAQ: shipping, fees, returns/exchange, warranty, payment, contact."""
    return policy_search(query, shop=_shop(config)) or {"message": "no policy found"}


@tool
async def get_my_info(config: RunnableConfig) -> dict:
    """Profile of the logged-in customer (name, phone, email, address)."""
    async with async_session_maker() as s:
        c = await s.get(Customer, _me(config))
    if c and c.shop_id != _shop(config):
        c = None
    return {"name": c.name, "phone": c.phone, "email": c.email, "address": c.address} if c else {"error": "not found"}


def _order(o: ShopOrder) -> dict:
    return {"code": o.code, "items": o.items, "total_vnd": o.total, "status": o.status,
            "order_date": o.order_date, "shipping_address": o.shipping_address, "tracking": o.tracking}


@tool
async def get_my_orders(config: RunnableConfig) -> list | dict:
    """List the logged-in customer's orders (newest first). Use for 'my orders' / 'how many orders'."""
    async with async_session_maker() as s:
        rows = (await s.execute(select(ShopOrder).where(ShopOrder.shop_id == _shop(config), ShopOrder.customer_id == _me(config)).order_by(ShopOrder.id.desc()))).scalars().all()
    return [_order(o) for o in rows] or {"message": "no orders"}


@tool
async def track_order(order_code: str, config: RunnableConfig) -> dict:
    """Status/tracking of one order by code. Only works for the logged-in customer's own orders."""
    async with async_session_maker() as s:
        o = (await s.execute(select(ShopOrder).where(ShopOrder.shop_id == _shop(config), ShopOrder.code == order_code.strip().upper(),
                                                     ShopOrder.customer_id == _me(config)))).scalars().first()
    return _order(o) if o else {"error": "order not found for this customer"}
