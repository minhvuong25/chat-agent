import React from "react";
import { ArrowRightOutlined, HomeOutlined, MobileOutlined, ShoppingOutlined, SkinOutlined } from "@ant-design/icons";

export type Product = {
  sku: string; name: string; category: string; price_vnd: number;
  in_stock?: boolean; stock?: number; stock_status?: string; url?: string; image?: string;
};

export const vnd = (n: number) => new Intl.NumberFormat("vi-VN").format(n) + "đ";

// strip diacritics so category matching ignores accents
const fold = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").toLowerCase();
const categoryIcon = (c: string) => {
  const f = fold(c || "");
  if (f.includes("dien thoai")) return <MobileOutlined />;
  if (f.includes("gia dung")) return <HomeOutlined />;
  if (f.includes("thoi trang")) return <SkinOutlined />;
  return <ShoppingOutlined />;
};
const safeUrl = (u?: string) => (u && /^https?:\/\//i.test(u) ? u : undefined);

const Stock: React.FC<{ p: Product }> = ({ p }) => {
  if (p.stock_status === "unverified") return <span className="text-[12px] font-medium" style={{ color: "var(--slate)" }}>Đang xác nhận tồn kho</span>;
  if (!p.in_stock) return <span className="text-[12px] font-medium" style={{ color: "var(--brick)" }}>Hết hàng</span>;
  if ((p.stock ?? 99) <= 5) return <span className="text-[12px] font-medium" style={{ color: "var(--brick)" }}>Chỉ còn {p.stock}</span>;
  return (
    <span className="text-[12px] font-medium inline-flex items-center gap-1" style={{ color: "var(--leaf)" }}>
      <i className="inline-block w-1.5 h-1.5 rounded-full" style={{ background: "var(--leaf)" }} />Còn hàng
    </span>
  );
};

const ProductCards: React.FC<{ items: Product[] }> = ({ items }) => (
  <div className="tag-row" role="list" aria-label="Sản phẩm gợi ý">
    {items.map((p) => {
      const href = safeUrl(p.url);
      return (
        <div key={p.sku} role="listitem" className={`tag-card ${p.in_stock === false ? "is-out" : ""}`}>
          <div className="tag-thumb">
            {safeUrl(p.image) ? <img src={p.image} alt={p.name} loading="lazy" /> : categoryIcon(p.category)}
          </div>
          <div className="p-3 flex flex-col gap-1.5 flex-1">
            <div className="text-[11.5px] uppercase tracking-wide" style={{ color: "var(--slate)" }}>{p.category}</div>
            <div className="text-[14px] font-semibold leading-snug line-clamp-2" style={{ minHeight: 38 }}>{p.name}</div>
            <div className="mono text-[15px] font-semibold">{vnd(p.price_vnd)}</div>
            <Stock p={p} />
            {href && (
              <a href={href} target="_blank" rel="noopener noreferrer"
                 className="mt-auto pt-1 text-[13px] font-medium inline-flex items-center gap-1"
                 style={{ color: "var(--lagoon)" }}>
                Xem sản phẩm <ArrowRightOutlined />
              </a>
            )}
          </div>
        </div>
      );
    })}
  </div>
);

export default ProductCards;
