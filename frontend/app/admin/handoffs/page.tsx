"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Button, Empty, Segmented, Table, Typography, message } from "antd";
import { CheckOutlined } from "@ant-design/icons";
import AdminShell from "../Shell";
import { adminGet, adminPost } from "../api";

type Row = { id: string; created: string; customer: string; note: string; last_question: string; thread_key: string; status: string };
const fmt = (s: string) => new Date(s).toLocaleString("vi-VN");

export default function Handoffs() {
  const [status, setStatus] = useState<"open" | "done">("open");
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { setRows(await adminGet<Row[]>(`/admin/handoffs?status=${status}`)); } finally { setLoading(false); }
  }, [status]);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const done = async (r: Row) => {
    try { await adminPost(`/admin/handoffs/${r.id}/done`, {}); message.success("Đã đánh dấu xử lý"); load(); }
    catch (e: any) { message.error(e.message); }
  };

  return (
    <AdminShell active="handoffs">
      <main className="max-w-6xl mx-auto p-4 md:p-6">
        <Typography.Title level={3} className="!mb-1">Yêu cầu hỗ trợ</Typography.Title>
        <Typography.Paragraph type="secondary">
          Khách bấm &ldquo;Gặp nhân viên&rdquo; trong khung chat. Hãy liên hệ khách theo thông tin của họ, rồi đánh dấu đã xử lý.
        </Typography.Paragraph>
        <div className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Segmented className="mb-4" value={status} onChange={(v) => setStatus(v as any)}
            options={[{ label: "Đang chờ", value: "open" }, { label: "Đã xử lý", value: "done" }]} />
          <Table<Row>
            rowKey="id" loading={loading} dataSource={rows} size="middle" scroll={{ x: 760 }} pagination={false}
            locale={{ emptyText: <Empty description={status === "open" ? "Chưa có yêu cầu nào đang chờ." : "Chưa có yêu cầu nào đã xử lý."} /> }}
            columns={[
              { title: "Khách", dataIndex: "customer", width: 170 },
              { title: "Khách cần gì", dataIndex: "note", render: (v: string) => v || <Typography.Text type="secondary">(không ghi chú)</Typography.Text> },
              { title: "Câu hỏi gần nhất", dataIndex: "last_question", ellipsis: true },
              { title: "Thời gian", dataIndex: "created", width: 180, render: fmt },
              ...(status === "open" ? [{ title: "", width: 140, render: (_: unknown, r: Row) => (
                <Button size="small" type="primary" icon={<CheckOutlined />} onClick={() => done(r)}>Đã xử lý</Button>) }] : []),
            ]}
          />
        </div>
      </main>
    </AdminShell>
  );
}
