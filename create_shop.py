"""Create a shop (tenant). Run from the backend/ folder:

  python ../create_shop.py my-shop "Tên shop"

Prints the secret (the shop's website backend signs customer tokens with it, claims must include "shop": KEY)
and a generated admin password (shown once). Re-running for an existing key rotates both.
"""
import asyncio, secrets, sys

sys.path.insert(0, "app")
from sqlmodel import SQLModel
from core.shops import KEY_RE, hash_password
import db.models.integrations, db.models.clarify, db.models.chat_log, db.models.handoff, db.models.shop  # noqa: F401
from db.database import create_db_and_tables, async_session_maker
from db.models.shop import Shop


async def main(key: str, name: str):
    if not KEY_RE.match(key) or key == "default":
        sys.exit("key: 2-39 chars of a-z 0-9 -, not 'default'")
    secret, pw = secrets.token_urlsafe(32), secrets.token_urlsafe(9)
    await create_db_and_tables()
    async with async_session_maker() as s:
        row = await s.get(Shop, key) or Shop(key=key, name=name, secret=secret, admin_hash="")
        row.name, row.secret, row.admin_hash = name, secret, hash_password(pw)
        s.add(row)
        await s.commit()
    print(f"shop: {key}\nsecret: {secret}\nadmin password: {pw}\nadmin login: shop key '{key}' + this password")


if len(sys.argv) != 3:
    sys.exit(__doc__)
asyncio.run(main(sys.argv[1], sys.argv[2]))
