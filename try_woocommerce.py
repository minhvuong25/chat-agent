"""Try the WooCommerce connector against a LOCAL site (read-only, writes nothing, does not touch the chat database).

  set WC_KEY=ck_...  &  set WC_SECRET=cs_...      (WooCommerce > Settings > Advanced > REST API, permission: Read)
  python ../try_woocommerce.py https://nhuago.test

Local Laragon domains resolve to 127.0.0.1, which the production SSRF guard refuses on purpose. This script switches that
guard off inside its own process only; the app code is unchanged. Laragon's self-signed certificate is accepted here only.
"""
import asyncio, os, sys

sys.path.insert(0, "app")
import httpx
from core import connectors, netsafe

netsafe.assert_public_url = lambda url, https_only=False: url  # script-local: allow localhost
import core.connectors as cn
cn.assert_public_url = netsafe.assert_public_url


async def main(base: str):
    key, secret = os.environ.get("WC_KEY"), os.environ.get("WC_SECRET")
    if not key or not secret:
        sys.exit("set WC_KEY and WC_SECRET first")
    async with httpx.AsyncClient(verify=False) as client:  # self-signed local certificate
        items = await connectors.fetch_woocommerce(client, base.rstrip("/"), {"key": key, "secret": secret})
    print(f"{len(items)} products")
    for p in items[:5]:
        print(f"  {p['sku']:<14} {p['price']:>10,}đ  stock={p['stock']:>4}  {p['name'][:50]}")
    untracked = sum(p["stock"] == -1 for p in items)
    print(f"stock not tracked (-1): {untracked}, out of stock (0): {sum(p['stock'] == 0 for p in items)}")


asyncio.run(main(sys.argv[1]))
