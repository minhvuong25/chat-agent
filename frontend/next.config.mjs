// Clickjacking protection: only /embed may be framed, and only by the sites listed in EMBED_ALLOWED_ORIGINS
// (space separated, e.g. "https://shop.example.com https://www.shop.example.com"). Everything else may not be framed.
const embedOrigins = (process.env.EMBED_ALLOWED_ORIGINS || "").split(/\s+/).filter(Boolean);

export default {
  async headers() {
    return [
      { source: "/embed", headers: [{ key: "Content-Security-Policy", value: `frame-ancestors 'self' ${embedOrigins.join(" ")}`.trim() }] },
      {
        source: "/((?!embed).*)",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
        ],
      },
    ];
  },
};
