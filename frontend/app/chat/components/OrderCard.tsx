import React from "react";
import { message } from "antd";
import { CheckOutlined, CopyOutlined } from "@ant-design/icons";
import { vnd } from "./ProductCards";

export type Order = {
  code: string; items: string; total_vnd: number; status: string; order_date: string; tracking?: string;
};

const STEPS = ["Đã đặt", "Đóng gói", "Đang giao", "Đã giao"];
const STAGE: Record<string, number> = { pending: 0, packing: 1, shipping: 2, delivered: 3 };
const LABEL: Record<string, string> = {
  pending: "Chờ xử lý", packing: "Đang đóng gói", shipping: "Đang giao", delivered: "Đã giao", cancelled: "Đã hủy",
};

const copy = async (text: string) => {
  try { await navigator.clipboard.writeText(text); message.success("Đã sao chép mã vận đơn"); }
  catch { message.error("Không sao chép được"); }
};

const OrderCard: React.FC<{ order: Order }> = ({ order }) => {
  const cancelled = order.status === "cancelled";
  const stage = STAGE[order.status] ?? 0;
  const lines = order.items.split(";").map((s) => s.trim()).filter(Boolean);
  const badgeColor = cancelled ? "var(--brick)" : order.status === "delivered" ? "var(--leaf)" : "var(--lagoon)";

  return (
    <div className="receipt">
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="mono text-[14px] font-semibold">{order.code}</div>
          <div className="text-[12px]" style={{ color: "var(--slate)" }}>{order.order_date}</div>
        </div>
        <span className="text-[12px] font-semibold px-2.5 py-1 rounded-full"
              style={{ color: badgeColor, background: "var(--mist)" }}>
          {LABEL[order.status] ?? order.status}
        </span>
      </div>

      {!cancelled && (
        <div className="steps mt-4" role="img" aria-label={`Trạng thái: ${LABEL[order.status] ?? order.status}`}>
          {STEPS.map((s, i) => (
            <div key={s} className={`step ${i < stage ? "done" : i === stage ? "current" : ""} ${i <= stage && order.status === "delivered" ? "done" : ""}`}>
              <div className="dot">{(i < stage || order.status === "delivered") && <CheckOutlined />}</div>
              <span className="mt-1.5">{s}</span>
            </div>
          ))}
        </div>
      )}

      <div className="receipt-tear" />

      <ul className="text-[13.5px] flex flex-col gap-1">
        {lines.map((l) => <li key={l}>{l}</li>)}
      </ul>
      <div className="flex items-center justify-between mt-3">
        <span className="text-[12px]" style={{ color: "var(--slate)" }}>Tổng cộng</span>
        <span className="mono text-[16px] font-semibold">{vnd(order.total_vnd)}</span>
      </div>
      {order.tracking ? (
        <button type="button" onClick={() => copy(order.tracking!)} aria-label="Sao chép mã vận đơn"
                className="mt-3 w-full flex items-center justify-between text-[12.5px] px-3 py-2 rounded-lg"
                style={{ background: "var(--mist)", color: "var(--ink)" }}>
          <span>Mã vận đơn <b className="mono ml-1">{order.tracking}</b></span>
          <CopyOutlined />
        </button>
      ) : (
        !cancelled && <div className="mt-3 text-[12.5px]" style={{ color: "var(--slate)" }}>Chưa có mã vận đơn</div>
      )}
    </div>
  );
};

export default OrderCard;
