import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from api.department_routers import department_router
from api.chat_routes import chat_router
from api.employee_routers import employee_router
from api.auth_routes import auth_router
from api.admin_routes import admin_router
from api.channel_routes import channel_router
from api.super_routes import super_router
from api.public_routes import public_router
from core.retention import retention_loop
from core.scheduler import sync_loop
from db.database import create_db_and_tables
import db.models.lead, db.models.integrations, db.models.clarify, db.models.chat_log, db.models.handoff, db.models.shop, db.models.tenancy, db.models.employee, db.models.department, db.models.order  # noqa: F401 register tables
from fastapi.middleware.cors import CORSMiddleware
from core.config import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    await create_db_and_tables()  # creates only missing tables
    tasks = [asyncio.create_task(retention_loop()), asyncio.create_task(sync_loop())]
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(lifespan=lifespan)
# Cross-domain is allowed. For production environments, 
# please change * to a specific domain name
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(channel_router)
app.include_router(super_router)
app.include_router(public_router)
if settings.DEBUG:  # legacy unauthenticated admin APIs
    app.include_router(department_router)
    app.include_router(employee_router)






