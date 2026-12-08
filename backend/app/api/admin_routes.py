import asyncio
import re
from pathlib import Path
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import case, func, or_, select

from core.auth import admin_user, make_token
from core.config import settings
from core.shops import check_password, get_shop
from core.ratelimit import per_ip
from db.database import async_session_maker
from ai.rag import policy_search as kb
from ai.rag.policy_search import add_faq
from uuid import uuid4
from core import channels, connectors, notify, tenancy, webcrawl
from core.catalog import import_products
from core.netsafe import assert_public_url
from db.models.integrations import ShopChannel, ShopConnector, WebSource
from core.clarify import scan_prices
from db.models.clarify import Clarification
from db.models.shop import Product
from core.docs import MAX_BYTES, to_text
from db.models.chat_log import ChatLog
from db.models.handoff import Handoff
from db.models.lead import Lead

admin_router = APIRouter(prefix="/admin", tags=["admin"])

# a turn needs a human look if the customer rated it down, a search found nothing, or it errored
_NEEDS_REVIEW = or_(ChatLog.feedback == -1, ChatLog.miss == 1, ChatLog.error != "")


class AdminLogin(BaseModel):
    password: str
    shop: str = "default"


@admin_router.post("/login", dependencies=[Depends(per_ip("admin-login", 5, 60))])
async def admin_login(body: AdminLogin):
    shop = await get_shop(body.shop)
    if not shop or not shop.admin_hash:
        await asyncio.sleep(1)  # same answer for "no such shop" and "wrong password": no shop enumeration
        raise HTTPException(401, "Wrong shop or password")
    if not check_password(body.password, shop.admin_hash):
        await asyncio.sleep(1)  # ponytail: crude slowdown on top of the per-IP limit
        raise HTTPException(401, "Wrong shop or password")
    return {"token": make_token({"sub": 0, "name": "Admin", "role": "admin", "shop": shop.key}, ttl=8 * 3600, secret=shop.secret)}


def _day(s: str | None, end: bool = False) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(422, "date must be YYYY-MM-DD")
    return d + timedelta(days=1) if end else d


@admin_router.get("/conversations")
async def list_conversations(
    q: str | None = None,
    feedback: str = Query("any", pattern="^(any|up|down)$"),
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    adm: dict = Depends(admin_user),
):
    """One row per conversation (thread), newest first."""
    where = [ChatLog.shop_id == adm["shop"]]
    if q:
        like = f"%{q}%"
        where.append(or_(ChatLog.question.like(like), ChatLog.answer.like(like), ChatLog.customer_name.like(like)))
    if (f := _day(date_from)):
        where.append(ChatLog.create_time >= f)
    if (t := _day(date_to, end=True)):
        where.append(ChatLog.create_time < t)

    downs = func.sum(case((ChatLog.feedback == -1, 1), else_=0))
    ups = func.sum(case((ChatLog.feedback == 1, 1), else_=0))
    grouped = (
        select(ChatLog.thread_key, func.max(ChatLog.customer_name).label("customer"), func.count().label("turns"),
               func.min(ChatLog.create_time).label("first_at"), func.max(ChatLog.create_time).label("last_at"),
               downs.label("downs"), ups.label("ups"))
        .where(*where).group_by(ChatLog.thread_key)
    )
    if feedback == "down":
        grouped = grouped.having(downs > 0)
    elif feedback == "up":
        grouped = grouped.having(ups > 0)

    async with async_session_maker() as s:
        total = (await s.execute(select(func.count()).select_from(grouped.subquery()))).scalar_one()
        rows = (await s.execute(grouped.order_by(func.max(ChatLog.create_time).desc())
                                .limit(page_size).offset((page - 1) * page_size))).all()
        keys = [r.thread_key for r in rows]
        first_q: dict[str, str] = {}
        if keys:  # first question of each thread as a title
            for k, question in (await s.execute(
                    select(ChatLog.thread_key, ChatLog.question).where(ChatLog.thread_key.in_(keys))
                    .order_by(ChatLog.create_time.desc()))).all():
                first_q[k] = question  # ends with the earliest because of the desc order
    return {
        "total": total,
        "items": [{"thread_key": r.thread_key, "customer": r.customer, "turns": r.turns, "title": first_q.get(r.thread_key, ""),
                   "first_at": r.first_at, "last_at": r.last_at, "downs": int(r.downs or 0), "ups": int(r.ups or 0)}
                  for r in rows],
    }


@admin_router.get("/conversations/{thread_key:path}")
async def conversation_detail(thread_key: str, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        rows = (await s.execute(select(ChatLog).where(ChatLog.shop_id == adm["shop"], ChatLog.thread_key == thread_key)
                                .order_by(ChatLog.create_time))).scalars().all()
    if not rows:
        raise HTTPException(404, "Not found")
    return [{"run_id": r.run_id, "created": r.create_time, "customer": r.customer_name, "question": r.question,
             "answer": r.answer, "tools": [t for t in r.tools.split(",") if t], "latency_ms": r.latency_ms,
             "model": r.model, "feedback": r.feedback, "feedback_note": r.feedback_note, "error": r.error}
            for r in rows]


@admin_router.get("/summary")
async def summary(adm: dict = Depends(admin_user)):
    """Headline numbers for the admin overview cards."""
    async with async_session_maker() as s:
        r = (await s.execute(select(
            func.count(), func.count(func.distinct(ChatLog.thread_key)),
            func.sum(case((ChatLog.feedback == 1, 1), else_=0)), func.sum(case((ChatLog.feedback == -1, 1), else_=0)),
            func.avg(ChatLog.latency_ms), func.sum(case((ChatLog.error != "", 1), else_=0))).where(ChatLog.shop_id == adm["shop"]))).one()
    turns, convs, ups, downs, avg_ms, errors = r
    async with async_session_maker() as s2:
        unanswered_open = (await s2.execute(select(func.count()).select_from(ChatLog).where(ChatLog.shop_id == adm["shop"], _NEEDS_REVIEW, ChatLog.resolved == 0))).scalar_one()
        handoffs_open = (await s2.execute(select(func.count()).select_from(Handoff).where(Handoff.shop_id == adm["shop"], Handoff.status == "open"))).scalar_one()
    async with async_session_maker() as s4:
        leads_open = (await s4.execute(select(func.count()).select_from(Lead).where(Lead.shop_id == adm["shop"], Lead.status == "new"))).scalar_one()
    async with async_session_maker() as s3:
        clarifications_open = (await s3.execute(select(func.count()).select_from(Clarification).where(
            Clarification.shop_id == adm["shop"], Clarification.status == "open"))).scalar_one()
    return {"turns": turns or 0, "conversations": convs or 0, "ups": int(ups or 0), "downs": int(downs or 0),
            "avg_latency_ms": int(avg_ms or 0), "errors": int(errors or 0),
            "unanswered_open": unanswered_open, "handoffs_open": handoffs_open,
            "clarifications_open": clarifications_open, "leads_open": leads_open,
            "shop": adm["shop"], "shop_name": adm["shop_name"]}


@admin_router.get("/unanswered")
async def list_unanswered(status: str = Query("open", pattern="^(open|resolved)$"), page: int = Query(1, ge=1),
                          page_size: int = Query(20, ge=1, le=100), adm: dict = Depends(admin_user)):
    cond = [ChatLog.shop_id == adm["shop"], _NEEDS_REVIEW, ChatLog.resolved == (0 if status == "open" else 1)]
    async with async_session_maker() as s:
        total = (await s.execute(select(func.count()).select_from(ChatLog).where(*cond))).scalar_one()
        rows = (await s.execute(select(ChatLog).where(*cond).order_by(ChatLog.create_time.desc())
                                .limit(page_size).offset((page - 1) * page_size))).scalars().all()
    return {"total": total, "items": [
        {"run_id": r.run_id, "created": r.create_time, "customer": r.customer_name, "question": r.question,
         "answer": r.answer, "reason": r.feedback_note, "down": r.feedback == -1, "miss": bool(r.miss),
         "error": r.error, "thread_key": r.thread_key} for r in rows]}


class Resolve(BaseModel):
    action: str  # "dismiss" | "add_faq"
    question: str = ""
    answer: str = ""


@admin_router.post("/unanswered/{run_id}/resolve")
async def resolve_unanswered(run_id: str, body: Resolve, adm: dict = Depends(admin_user)):
    if body.action not in ("dismiss", "add_faq"):
        raise HTTPException(422, "action must be dismiss or add_faq")
    async with async_session_maker() as s:
        row = await s.get(ChatLog, run_id)
        if not row or row.shop_id != adm["shop"]:
            raise HTTPException(404, "Not found")
        if body.action == "add_faq":
            try:
                add_faq(body.question or row.question, body.answer, adm["shop"])
            except ValueError as e:
                raise HTTPException(422, str(e))
        row.resolved = 1
        await s.commit()
    return {"ok": True}


@admin_router.get("/handoffs")
async def list_handoffs(status: str = Query("open", pattern="^(open|done)$"), adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        rows = (await s.execute(select(Handoff).where(Handoff.shop_id == adm["shop"], Handoff.status == status)
                                .order_by(Handoff.create_time.desc()).limit(200))).scalars().all()
        out = []
        for h in rows:  # show what the customer last asked, for context
            last = (await s.execute(select(ChatLog.question).where(ChatLog.thread_key == h.thread_key)
                                    .order_by(ChatLog.create_time.desc()).limit(1))).scalar()
            out.append({"id": h.id, "created": h.create_time, "customer": h.customer_name, "note": h.note,
                        "last_question": last or "", "thread_key": h.thread_key, "status": h.status})
    return out


@admin_router.post("/handoffs/{handoff_id}/done")
async def finish_handoff(handoff_id: str, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        h = await s.get(Handoff, handoff_id)
        if not h or h.shop_id != adm["shop"]:
            raise HTTPException(404, "Not found")
        h.status = "done"
        await s.commit()
    return {"ok": True}


@admin_router.delete("/customers/{customer_id}/data")
async def erase_customer_data(customer_id: int, adm: dict = Depends(admin_user)):
    """Right-to-erasure: remove every chat log and hand-off request of one customer."""
    from sqlalchemy import delete
    async with async_session_maker() as s:
        logs = (await s.execute(delete(ChatLog).where(ChatLog.shop_id == adm["shop"], ChatLog.customer_id == customer_id))).rowcount
        hand = (await s.execute(delete(Handoff).where(Handoff.shop_id == adm["shop"], Handoff.customer_id == customer_id))).rowcount
        leads = (await s.execute(delete(Lead).where(Lead.shop_id == adm["shop"], Lead.customer_id == customer_id))).rowcount
        await s.commit()
    return {"chat_logs_deleted": logs or 0, "handoffs_deleted": hand or 0, "leads_deleted": leads or 0}


# ---- knowledge files and product list (per shop) ----
_NAME_OK = re.compile(r"^[\w\- .()]{1,100}$")


def _safe_name(name: str) -> str:
    n = Path(name or "").name.strip()
    if not _NAME_OK.match(n) or n.startswith("."):
        raise HTTPException(422, "Tên file chỉ gồm chữ, số, dấu cách, - _ . ( )")
    return n


@admin_router.get("/knowledge")
async def list_knowledge(adm: dict = Depends(admin_user)):
    d = kb.shop_dir(adm["shop"])
    files = [f for f in sorted(d.glob("*")) if f.is_file() and f.suffix in (".md", ".txt") and not f.name.endswith(".web.md")] if d.exists() else []
    return [{"name": kb.display_name(f.name),
             "stored": f.name, "size": f.stat().st_size, "modified": datetime.fromtimestamp(f.stat().st_mtime),
             "kind": "docx" if f.name.endswith(".docx.md") else "pdf" if f.name.endswith(".pdf.md") else "text"} for f in files]


@admin_router.post("/knowledge", dependencies=[Depends(per_ip("admin-upload", 30, 60))])
async def upload_knowledge(file: UploadFile = File(...), adm: dict = Depends(admin_user)):
    """Docx/pdf are converted to text and stored as '<name>.docx.md' / '<name>.pdf.md'; the same name replaces the old file."""
    name = _safe_name(file.filename)
    data = await file.read(MAX_BYTES + 1)
    try:
        text = to_text(name, data)
    except ValueError as e:
        raise HTTPException(422, str(e))
    stored = name if name.lower().endswith((".md", ".txt")) else name + ".md"
    d = kb.shop_dir(adm["shop"])
    d.mkdir(parents=True, exist_ok=True)
    (d / stored).write_text(text, encoding="utf-8")
    kb._chunks.cache_clear()
    flagged = await scan_prices(adm["shop"])
    return {"ok": True, "stored": stored, "chars": len(text), "flagged": flagged}


@admin_router.delete("/knowledge/{stored}")
async def delete_knowledge(stored: str, adm: dict = Depends(admin_user)):
    f = kb.shop_dir(adm["shop"]) / _safe_name(stored)
    if not f.is_file():
        raise HTTPException(404, "Not found")
    f.unlink()
    kb._chunks.cache_clear()
    await scan_prices(adm["shop"])  # closes items whose conflicting document is gone
    return {"ok": True}


@admin_router.post("/products", dependencies=[Depends(per_ip("admin-upload", 30, 60))])
async def upload_products(file: UploadFile = File(...), adm: dict = Depends(admin_user)):
    """Replace the shop's whole product list with a CSV (columns: sku,name,category,price,stock,description,url[,image])."""
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(422, "File quá lớn (tối đa 5 MB)")
    try:
        n = await import_products(adm["shop"], data.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as e:
        raise HTTPException(422, str(e))
    return {"ok": True, "products": n, "flagged": await scan_prices(adm["shop"])}


# ---- needs confirmation (price conflicts, unverified stock) ----
@admin_router.get("/clarifications")
async def list_clarifications(status: str = Query("open", pattern="^(open|resolved)$"), adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        rows = (await s.execute(select(Clarification).where(Clarification.shop_id == adm["shop"], Clarification.status == status)
                                .order_by(Clarification.create_time.desc()).limit(200))).scalars().all()
    return [{"id": r.id, "kind": r.kind, "sku": r.sku, "name": r.product_name, "source": r.source, "catalog": r.catalog_value,
             "other": r.other_value, "excerpt": r.excerpt, "created": r.create_time, "resolution": r.resolution} for r in rows]


class ResolveClar(BaseModel):
    action: str  # price_mismatch: use_other | keep    stock_check: set (needs value) | dismiss
    value: int | None = None


@admin_router.post("/clarifications/{cid}/resolve")
async def resolve_clarification(cid: str, body: ResolveClar, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        c = await s.get(Clarification, cid)
        if not c or c.shop_id != adm["shop"] or c.status != "open":
            raise HTTPException(404, "Not found")
        p = (await s.execute(select(Product).where(Product.shop_id == c.shop_id, Product.sku == c.sku))).scalars().first()
        now = datetime.now()
        if c.kind == "price_mismatch" and body.action in ("use_other", "keep"):
            if body.action == "use_other" and p:
                p.price, p.edit_time = c.other_value, now
            c.resolution = f"giá {c.other_value:,}đ" if body.action == "use_other" else f"giữ giá {c.catalog_value:,}đ"
        elif c.kind == "stock_check" and body.action == "set" and body.value is not None and body.value >= 0:
            if p:
                p.stock, p.edit_time = body.value, now  # edit_time = "confirmed now"
            c.resolution = f"tồn kho {body.value}"
        elif body.action == "dismiss":
            c.resolution = "bỏ qua"
        else:
            raise HTTPException(422, "Invalid action")
        c.status, c.edit_time = "resolved", now
        await s.commit()
    return {"ok": True}


@admin_router.post("/clarifications/scan")
async def rescan(adm: dict = Depends(admin_user)):
    return {"flagged": await scan_prices(adm["shop"])}


# ---- web sources (the shop's own website) ----
def _src(r: WebSource) -> dict:
    return {"id": r.id, "url": r.url, "status": r.status, "error": r.error, "pages": r.pages, "last_fetched": r.last_fetched}


@admin_router.get("/web-sources")
async def list_web_sources(adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        rows = (await s.execute(select(WebSource).where(WebSource.shop_id == adm["shop"]).order_by(WebSource.create_time))).scalars().all()
    return [_src(r) for r in rows]


class WebSourceIn(BaseModel):
    url: str


@admin_router.post("/web-sources", dependencies=[Depends(per_ip("admin-upload", 30, 60))])
async def add_web_source(body: WebSourceIn, bg: BackgroundTasks, adm: dict = Depends(admin_user)):
    try:
        url = assert_public_url(body.url)
    except ValueError as e:
        raise HTTPException(422, str(e))
    async with async_session_maker() as s:
        mine = (await s.execute(select(WebSource).where(WebSource.shop_id == adm["shop"]))).scalars().all()
        if len(mine) >= 10:
            raise HTTPException(422, "Tối đa 10 nguồn web cho mỗi shop")
        if any(m.url == url for m in mine):
            raise HTTPException(422, "Nguồn này đã có")
        now = datetime.now()
        row = WebSource(id=str(uuid4()), shop_id=adm["shop"], url=url, create_time=now, edit_time=now)
        s.add(row)
        await s.commit()
    bg.add_task(webcrawl.refresh, adm["shop"], row.id)
    return _src(row)


@admin_router.post("/web-sources/{sid}/refresh", dependencies=[Depends(per_ip("admin-upload", 30, 60))])
async def refresh_web_source(sid: str, bg: BackgroundTasks, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        row = await s.get(WebSource, sid)
    if not row or row.shop_id != adm["shop"]:
        raise HTTPException(404, "Not found")
    bg.add_task(webcrawl.refresh, adm["shop"], sid)
    return {"ok": True}


@admin_router.delete("/web-sources/{sid}")
async def delete_web_source(sid: str, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        row = await s.get(WebSource, sid)
        if not row or row.shop_id != adm["shop"]:
            raise HTTPException(404, "Not found")
        (kb.shop_dir(adm["shop"]) / webcrawl.web_file(row)).unlink(missing_ok=True)
        await s.delete(row)
        await s.commit()
    kb._chunks.cache_clear()
    await scan_prices(adm["shop"])
    return {"ok": True}


# ---- selling-platform connector ----
class ConnectorIn(BaseModel):
    platform: str
    base_url: str
    key: str = ""
    secret: str = ""
    token: str = ""


def _conn(r: ShopConnector | None) -> dict | None:
    return None if not r else {"platform": r.platform, "base_url": r.base_url, "last_sync": r.last_sync,
                               "last_status": r.last_status, "last_count": r.last_count}  # never returns credentials


@admin_router.get("/connector")
async def get_connector(adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        return _conn(await s.get(ShopConnector, adm["shop"]))


@admin_router.put("/connector", dependencies=[Depends(per_ip("admin-upload", 30, 60))])
async def save_connector(body: ConnectorIn, adm: dict = Depends(admin_user)):
    """Save the credentials and sync once right away, so a wrong key is reported immediately."""
    if body.platform not in connectors.PLATFORMS:
        raise HTTPException(422, "platform must be one of " + ", ".join(connectors.PLATFORMS))
    creds = {k: getattr(body, k).strip() for k in connectors.PLATFORMS[body.platform]}
    try:
        if not all(creds.values()):
            raise ValueError("Thiếu thông tin đăng nhập API: " + ", ".join(connectors.PLATFORMS[body.platform]))
        base = connectors.normalize_base(body.base_url)
    except ValueError as e:
        raise HTTPException(422, str(e))
    async with async_session_maker() as s:
        row = await s.get(ShopConnector, adm["shop"]) or ShopConnector(shop_id=adm["shop"], platform="", base_url="")
        row.platform, row.base_url, row.secret_enc, row.edit_time = body.platform, base, connectors.encrypt(creds), datetime.now()
        s.add(row)
        await s.commit()
    await connectors.sync(adm["shop"])
    async with async_session_maker() as s:
        return _conn(await s.get(ShopConnector, adm["shop"]))


@admin_router.post("/connector/sync", dependencies=[Depends(per_ip("admin-upload", 30, 60))])
async def sync_connector(adm: dict = Depends(admin_user)):
    try:
        await connectors.sync(adm["shop"])
    except KeyError:
        raise HTTPException(404, "Chưa kết nối nền tảng nào")
    async with async_session_maker() as s:
        return _conn(await s.get(ShopConnector, adm["shop"]))


@admin_router.delete("/connector")
async def delete_connector(adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        row = await s.get(ShopConnector, adm["shop"])
        if row:
            await s.delete(row)
            await s.commit()
    return {"ok": True}


# ---- chat channels (Messenger, Zalo OA) ----
@admin_router.get("/channels")
async def list_channels(adm: dict = Depends(admin_user)):
    out = []
    for ch in channels.FIELDS:
        async with async_session_maker() as s:
            row = await s.get(ShopChannel, (adm["shop"], ch))
        out.append({"channel": ch, "configured": bool(row and row.secret_enc), "last_error": row.last_error if row else "",
                    "token_expires": row.token_expires if row else None,
                    "webhook_path": f"/channels/{ch}/{adm['shop']}"})  # credentials are never returned
    return out


@admin_router.put("/channels/{channel}", dependencies=[Depends(per_ip("admin-upload", 30, 60))])
async def save_channel(channel: str, body: dict[str, str], adm: dict = Depends(admin_user)):
    if channel not in channels.FIELDS:
        raise HTTPException(404, "Not found")
    required, optional = channels.FIELDS[channel]
    creds = {k: str(body.get(k, "")).strip()[:500] for k in required + optional}
    if not all(creds[k] for k in required):
        raise HTTPException(422, "Thiếu: " + ", ".join(k for k in required if not creds[k]))
    expires = None
    if channel == "zalo" and creds.get("refresh_token"):
        expires = datetime.now() + timedelta(hours=24)  # access token lives ~25 h; refresh just before it ends
    await channels.save_creds(adm["shop"], channel, {k: v for k, v in creds.items() if v}, expires)
    return {"ok": True, "webhook_path": f"/channels/{channel}/{adm['shop']}"}


@admin_router.delete("/channels/{channel}")
async def delete_channel(channel: str, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        row = await s.get(ShopChannel, (adm["shop"], channel))
        if row:
            await s.delete(row)
            await s.commit()
    return {"ok": True}


# ---- leads: phone numbers customers left in the chat ----
@admin_router.get("/leads")
async def list_leads(status: str = Query("new", pattern="^(new|done)$"), adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        rows = (await s.execute(select(Lead).where(Lead.shop_id == adm["shop"], Lead.status == status)
                                .order_by(Lead.create_time.desc()).limit(300))).scalars().all()
    return [{"id": r.id, "phone": r.phone, "name": r.name, "context": r.context, "created": r.create_time,
             "thread_key": r.thread_key} for r in rows]


@admin_router.post("/leads/{lead_id}/done")
async def finish_lead(lead_id: str, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        r = await s.get(Lead, lead_id)
        if not r or r.shop_id != adm["shop"]:
            raise HTTPException(404, "Not found")
        r.status = "done"
        await s.commit()
    return {"ok": True}


@admin_router.delete("/leads/{lead_id}")
async def delete_lead(lead_id: str, adm: dict = Depends(admin_user)):
    async with async_session_maker() as s:
        r = await s.get(Lead, lead_id)
        if not r or r.shop_id != adm["shop"]:
            raise HTTPException(404, "Not found")
        await s.delete(r)
        await s.commit()
    return {"ok": True}


# ---- chat appearance and behaviour (what the shop owner may change; websites and quota are the operator's) ----
class BrandIn(BaseModel):
    bot_name: str | None = None
    color: str | None = None
    greeting: str | None = None
    persona: str | None = None
    suggestions: str | None = None  # one starter question per line (max 4)
    contacts: str | None = None  # one per line: Name | number or text | optional link (max 4)


@admin_router.get("/config")
async def get_config(adm: dict = Depends(admin_user)):
    c = await tenancy.get_config(adm["shop"])
    u = (await tenancy.usage()).get(adm["shop"], {})
    return {"bot_name": c.bot_name, "color": c.color, "greeting": c.greeting, "persona": c.persona,
            "suggestions": "\n".join(c.suggestions), "contacts": tenancy.contacts_text(c.contacts, plain=True),
            "domains": c.domains, "daily_limit": c.daily_limit, "active": c.active,
            "today_messages": u.get("today_messages", 0), "messages": u.get("messages", 0),
            "shop": adm["shop"], "shop_name": adm["shop_name"]}


@admin_router.put("/config")
async def put_config(body: BrandIn, adm: dict = Depends(admin_user)):
    try:
        await tenancy.save_config(adm["shop"], **body.model_dump(exclude_none=True))  # "" clears a field
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


# ---- where staff alerts go (hand-off requests, new phone numbers) ----
class NotifyIn(BaseModel):
    telegram_token: str | None = None  # None keeps the saved value, "" clears it
    telegram_chat: str | None = None
    webhook: str | None = None


@admin_router.get("/notify")
async def get_notify(adm: dict = Depends(admin_user)):
    """Never returns a token or webhook URL: only whether one is set, the chat id and the webhook host."""
    from urllib.parse import urlparse
    from db.models.tenancy import ShopNotify
    d = await notify.get_dest(adm["shop"])
    async with async_session_maker() as s:
        row = await s.get(ShopNotify, adm["shop"])
    return {"telegram_set": bool(d.get("tg_token")), "telegram_chat": d.get("tg_chat", ""),
            "webhook_set": bool(d.get("webhook")), "webhook_host": urlparse(d["webhook"]).hostname if d.get("webhook") else "",
            "last_error": row.last_error if row else ""}


@admin_router.put("/notify", dependencies=[Depends(per_ip("admin-notify", 20, 60))])
async def put_notify(body: NotifyIn, adm: dict = Depends(admin_user)):
    try:
        await notify.save_dest(adm["shop"], body.telegram_token, body.telegram_chat, body.webhook)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


@admin_router.post("/notify/test", dependencies=[Depends(per_ip("admin-notify", 20, 60))])
async def test_notify(adm: dict = Depends(admin_user)):
    err = await notify.send_test(adm["shop"])
    return {"ok": not err, "error": err}
