import { NextRequest, NextResponse } from "next/server";

// Public, cacheable look of a shop for widget.js (which runs on the customer's website and only knows this server).
const API = process.env.BACKEND_INTERNAL_URL || process.env.NEXT_PUBLIC_API_BASE_URL;
const HEADERS = { "Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=60, s-maxage=60" };

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const q = req.nextUrl.searchParams.get("shop") || "";
  const shop = /^[a-z0-9-]{1,40}$/.test(q) ? q : "default";
  try {
    const r = await fetch(`${API}/public/shop/${shop}`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    if (r.status === 404) return NextResponse.json({ enabled: false }, { headers: HEADERS });  // unknown shop: no launcher
    if (!r.ok) return NextResponse.json({}, { headers: HEADERS });
    const b = await r.json();
    return NextResponse.json({ name: b.name, bot_name: b.bot_name, color: b.color, enabled: b.enabled }, { headers: HEADERS });
  } catch {
    return NextResponse.json({}, { headers: HEADERS });  // backend down: widget keeps its defaults
  }
}
