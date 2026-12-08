"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Button, Empty, Popconfirm, Segmented, Table, Typography, message } from "antd";
import { CheckOutlined, DeleteOutlined, PhoneOutlined } from "@ant-design/icons";
import AdminShell from "../Shell";
import { adminDelete, adminGet, adminPost } from "../api";

type Row = { id: string; phone: string; name: string; context: string; created: string; thread_key: string };
const fmt = (s: string) => new Date(s).toLocaleString("vi-VN");

export default function Leads() {
  const [status, setStatus] = useState<"new" | "done">("new");
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { setRows(await adminGet<Row[]>(`/admin/leads?status=${status}`)); } finally { setLoading(false); }
  }, [status]);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const act = (fn: () => Promise<unknown>, ok: string) => async () => {
    try { await fn(); message.success(ok); load(); } catch (e: any) { message.error(e.message); }
  };

  return (
    <AdminShell active="leads">
      <main className="max-w-6xl mx-auto p-4 md:p-6">
        <Typography.Title level={3} className="!mb-1">Khách để lại số điện thoại</Typography.Title>
        <Typography.Paragraph type="secondary">
          Số điện thoại khách tự gõ vào khung chat. Hãy gọi lại cho khách rồi đánh dấu đã liên hệ. Dữ liệu này là thông tin cá nhân:
          tự xoá sau thời gian lưu trữ đã cấu hình, và xoá được từng người.
        </Typography.Paragraph>
        <div className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Segmented className="mb-4" value={status} onChange={(v) => setStatus(v as any)}
            options={[{ label: "Chưa gọi", value: "new" }, { label: "Đã liên hệ", value: "done" }]} />
          <Table<Row> rowKey="id" loading={loading} dataSource={rows} size="middle" scroll={{ x: 760 }} pagination={false}
            locale={{ emptyText: <Empty description={status === "new" ? "Chưa có khách nào để lại số." : "Chưa có mục nào đã liên hệ."} /> }}
            columns={[
              { title: "Số điện thoại", dataIndex: "phone", width: 160, render: (v: string) => <a href={`tel:${v}`} className="mono font-medium"><PhoneOutlined /> {v}</a> },
              { title: "Khách", dataIndex: "name", width: 150, render: (v: string) => v || <Typography.Text type="secondary">(chưa rõ)</Typography.Text> },
              { title: "Khách đang hỏi gì", dataIndex: "context", ellipsis: true },
              { title: "Thời gian", dataIndex: "created", width: 180, render: fmt },
              { title: "", width: 190, render: (_: unknown, r: Row) => (
                <div className="flex gap-2">
                  {status === "new" && <Button size="small" type="primary" icon={<CheckOutlined />} onClick={act(() => adminPost(`/admin/leads/${r.id}/done`, {}), "Đã đánh dấu")}>Đã gọi</Button>}
                  <Popconfirm title="Xoá số điện thoại này?" okText="Xoá" cancelText="Huỷ" onConfirm={act(() => adminDelete(`/admin/leads/${r.id}`), "Đã xoá")}>
                    <Button size="small" danger icon={<DeleteOutlined />} aria-label="Xoá" />
                  </Popconfirm>
                </div>) },
            ]} />
        </div>
      </main>
    </AdminShell>
  );
}
