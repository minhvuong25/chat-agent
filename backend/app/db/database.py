"""
database connection
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio.engine import create_async_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlmodel import SQLModel
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker,Session
from typing import AsyncGenerator

from core.config import settings
from functools import wraps
from typing import Annotated
from fastapi import Depends
import os


# connect_args = {"check_same_thread": False}
async_engine = create_async_engine(settings.DATABASE_URL)
# engine = create_engine(settings.DATABASE_URL);

async_session_maker = async_sessionmaker(
    async_engine, expire_on_commit=False, class_=AsyncSession
)

# sessionmaker = sessionmaker(
#     engine, expire_on_commit=False, class_=Session
# )

# def get_seesion():
#     with sessionmaker() as session:
#         yield session

def _add_missing_columns(sync_conn):
    """create_all only creates missing TABLES; add new columns to old tables (a column with a scalar default).
    ponytail: no indexes/constraints on added columns; use Alembic once the schema changes often."""
    from sqlalchemy import inspect
    insp = inspect(sync_conn)
    for t in SQLModel.metadata.sorted_tables:
        if not insp.has_table(t.name):
            continue
        have = {c["name"] for c in insp.get_columns(t.name)}
        for c in t.columns:
            if c.name in have:
                continue
            d = c.default.arg if c.default is not None and not callable(c.default.arg) else None
            dflt = f" DEFAULT {d!r}" if isinstance(d, (str, int, float)) else ""
            sync_conn.exec_driver_sql(f'ALTER TABLE {t.name} ADD COLUMN {c.name} {c.type.compile(sync_conn.dialect)}{dflt}')


async def create_db_and_tables():
    async with async_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        await conn.run_sync(_add_missing_columns)

# create_db_and_tables();

async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        yield session
        
SessionDep = Annotated[AsyncSession, Depends(get_async_session)]

def db_session(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        with async_session_maker() as session:
            try:
                result = f(session, *args, **kwargs)
                session.commit()
                return result
            except:
                session.rollback()
                raise

    return wrapper