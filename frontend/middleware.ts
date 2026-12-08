import { NextRequest, NextResponse } from "next/server";

// /embed may only be framed by 'self', by the websites registered for the shop in ?shop=<key> (set by the operator in
// /admin/super), and by EMBED_ALLOWED_ORIGINS (extra sites for every shop, e.g. your own test pages).
// Everything else keeps the strict header from next.config.mjs.
const ENV_ORIGINS = (process.env.EMBED_ALLOWED_ORIGINS || "").split(/\s+/).filter(Boolean);
// inside Docker the backend is reachable under another name than the public one
const API = process.env.BACKEND_INTERNAL_URL || process.env.NEXT_PUBLIC_API_BASE_URL;

const cache = new Map<string, { at: number; origins: string[] }>();

// ponytail: cached 60 s per server process, so a new website works within a minute and the backend is not asked per page view
async function shopOrigins(shop: string): Promise<string[]> {
  const hit = cache.get(shop);
  if (hit && Date.now() - hit.at < 60_000) return hit.origins;
  let origins: string[] = hit?.origins ?? [];  // backend down: keep the last known list
  try {
    const r = await fetch(`${API}/public/shop/${shop}/origins`, { cache: "no-store", signal: AbortSignal.timeout(2000) });
    origins = r.ok ? ((await r.json()).origins ?? []) : [];
  } catch { /* keep last known */ }
  if (cache.size > 500) cache.clear();
  cache.set(shop, { at: Date.now(), origins });
  return origins;
}

export async function middleware(req: NextRequest) {
  const q = req.nextUrl.searchParams.get("shop") || "";
  const shop = /^[a-z0-9-]{1,40}$/.test(q) ? q : "default";
  const res = NextResponse.next();
  res.headers.set("Content-Security-Policy", `frame-ancestors 'self' ${[...ENV_ORIGINS, ...(await shopOrigins(shop))].join(" ")}`.trim());
  return res;
}

export const config = { matcher: "/embed" };
