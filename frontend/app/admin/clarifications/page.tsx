"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Button, Empty, InputNumber, Segmented, Table, Tag, Typography, message } from "antd";
import AdminShell from "../Shell";
import { adminGet, adminPost } from "../api";

type Row = { id: string; kind: "price_mismatch" | "stock_check"; sku: string; name: string; source: string; catalog: number; other: number; excerpt: string; created: string; resolution: string };
const vnd = (n: number) => `${n.toLocaleString("vi-VN")}đ`;

export default function Clarifications() {
  const [status, setStatus] = useState<"open" | "resolved">("open");
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(false);
  const [stock, setStock] = useState<Record<string, number | null>>({});

  const load = useCallback(async () => {
    setLoading(true);
    try { setRows(await adminGet<Row[]>(`/admin/clarifications?status=${status}`)); } finally { setLoading(false); }
  }, [status]);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const resolve = async (id: string, action: string, value?: number) => {
    try { await adminPost(`/admin/clarifications/${id}/resolve`, { action, value }); message.success("Đã cập nhật"); load(); }
    catch (e: any) { message.error(e.message); }
  };

  return (
    <AdminShell active="clarifications">
      <main className="max-w-6xl mx-auto p-4 md:p-6">
        <Typography.Title level={3} className="!mb-1">Cần xác nhận</Typography.Title>
        <Typography.Paragraph type="secondary">
          Giá khác nhau giữa tài liệu và danh sách sản phẩm, hoặc tồn kho mà khách hỏi nhưng chưa được xác nhận gần đây.
          Trợ lý không tự đoán các số này; chọn hoặc nhập giá trị đúng để cập nhật.
        </Typography.Paragraph>
        <div className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Segmented className="mb-4" value={status} onChange={(v) => setStatus(v as any)}
            options={[{ label: "Đang chờ", value: "open" }, { label: "Đã xử lý", value: "resolved" }]} />
          <Table<Row> rowKey="id" loading={loading} dataSource={rows} size="middle" pagination={false} scroll={{ x: 820 }}
            locale={{ emptyText: <Empty description={status === "open" ? "Không có gì cần xác nhận." : "Chưa có mục nào đã xử lý."} /> }}
            columns={[
              { title: "Loại", width: 120, render: (_: unknown, r: Row) => r.kind === "price_mismatch" ? <Tag color="orange">Giá lệch</Tag> : <Tag color="blue">Tồn kho</Tag> },
              { title: "Sản phẩm", render: (_: unknown, r: Row) => <div><div className="font-medium">{r.name}</div><div className="text-[12px]" style={{ color: "var(--slate)" }}>{r.sku}</div></div> },
              { title: "Chi tiết", render: (_: unknown, r: Row) => r.kind === "price_mismatch" ? (
                <div className="text-[13.5px]">
                  Danh sách: <b>{vnd(r.catalog)}</b> · {r.source}: <b>{vnd(r.other)}</b>
                  <div className="text-[12px] italic" style={{ color: "var(--slate)" }}>&ldquo;{r.excerpt}&rdquo;</div>
                </div>) : <span className="text-[13.5px]">{r.source}.{r.sku ? ` Số hiện có: ${r.catalog}` : " Sản phẩm này không có trong danh sách sản phẩm, nên chỉ ghi nhận câu trả lời."}</span> },
              ...(status === "open" ? [{ title: "Xử lý", width: 300, render: (_: unknown, r: Row) => r.kind === "price_mismatch" ? (
                <div className="flex gap-2 flex-wrap">
                  <Button size="small" type="primary" onClick={() => resolve(r.id, "use_other")}>Dùng {vnd(r.other)}</Button>
                  <Button size="small" onClick={() => resolve(r.id, "keep")}>Giữ {vnd(r.catalog)}</Button>
                </div>) : (
                <div className="flex gap-2">
                  <InputNumber size="small" min={0} placeholder={r.sku ? "Số lượng thật" : "Số còn (ghi nhận)"} value={stock[r.id] ?? null} onChange={(v) => setStock({ ...stock, [r.id]: v })} />
                  <Button size="small" type="primary" disabled={stock[r.id] == null} onClick={() => resolve(r.id, "set", stock[r.id] as number)}>Lưu</Button>
                  <Button size="small" onClick={() => resolve(r.id, "dismiss")}>Bỏ qua</Button>
                </div>) }] : [{ title: "Kết quả", dataIndex: "resolution" }]),
            ]} />
        </div>
      </main>
    </AdminShell>
  );
}
