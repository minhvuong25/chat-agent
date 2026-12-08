// Clickjacking protection: nothing may be framed except /embed. Its header (which websites may frame it, per shop)
// is set at request time in middleware.ts; every other page may not be framed at all.
export default {
  async headers() {
    return [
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
