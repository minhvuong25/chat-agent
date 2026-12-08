"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Button, Popconfirm, Table, Tag, Typography, Upload, message } from "antd";
import { DeleteOutlined, UploadOutlined } from "@ant-design/icons";
import AdminShell from "../Shell";
import { adminDelete, adminGet, adminUpload } from "../api";
import { ChatChannels, PlatformConnector, WebSources } from "./Integrations";

type Row = { name: string; stored: string; size: number; modified: string; kind: "docx" | "pdf" | "text" };
const KIND = { docx: { label: "Word (ưu tiên)", color: "blue" }, pdf: { label: "PDF", color: "default" }, text: { label: "Văn bản", color: "default" } };

export default function Knowledge() {
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { setRows(await adminGet<Row[]>("/admin/knowledge")); } finally { setLoading(false); }
  }, []);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const send = (path: string, ok: (r: any) => string) => async (file: File) => {
    try { message.success(ok(await adminUpload(path, file))); await load(); }
    catch (e: any) { message.error(e.message); }
    return false; // we upload ourselves
  };

  return (
    <AdminShell active="knowledge">
      <main className="max-w-6xl mx-auto p-4 md:p-6 space-y-6">
        <section className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Typography.Title level={4} className="!mb-1">Tài liệu cho trợ lý</Typography.Title>
          <Typography.Paragraph type="secondary">
            Tải chính sách, hướng dẫn, bảng giá (.docx, .pdf, .md, .txt, tối đa 5 MB). Khi nội dung trùng chủ đề, file Word được ưu tiên.
            Tải lại file cùng tên sẽ thay bản cũ.
          </Typography.Paragraph>
          <Upload accept=".docx,.pdf,.md,.txt" showUploadList={false} multiple
            beforeUpload={send("/admin/knowledge", (r) => `Đã nạp ${r.stored} (${r.chars} ký tự)`)}>
            <Button type="primary" icon={<UploadOutlined />}>Tải tài liệu lên</Button>
          </Upload>
          <Table<Row> className="mt-4" rowKey="stored" loading={loading} dataSource={rows} size="middle" pagination={false} scroll={{ x: 560 }}
            columns={[
              { title: "Tên file", dataIndex: "name" },
              { title: "Loại", dataIndex: "kind", width: 150, render: (k: Row["kind"]) => <Tag color={KIND[k].color}>{KIND[k].label}</Tag> },
              { title: "Dung lượng", dataIndex: "size", width: 110, render: (n: number) => `${Math.max(1, Math.round(n / 1024))} KB` },
              { title: "Cập nhật", dataIndex: "modified", width: 170, render: (s: string) => new Date(s).toLocaleString("vi-VN") },
              { title: "", width: 70, render: (_: unknown, r: Row) => (
                <Popconfirm title="Xoá file này?" okText="Xoá" cancelText="Huỷ"
                  onConfirm={async () => { try { await adminDelete(`/admin/knowledge/${encodeURIComponent(r.stored)}`); load(); } catch (e: any) { message.error(e.message); } }}>
                  <Button size="small" danger icon={<DeleteOutlined />} aria-label={`Xoá ${r.name}`} />
                </Popconfirm>) },
            ]} />
        </section>

        <WebSources />
        <PlatformConnector />
        <ChatChannels />

        <section className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Typography.Title level={4} className="!mb-1">Danh sách sản phẩm (CSV)</Typography.Title>
          <Typography.Paragraph type="secondary">
            Tải file CSV có các cột: <code>sku, name, category, price, stock, description, url</code> (image không bắt buộc).
            Dùng file xuất từ WooCommerce (Sản phẩm &gt; Xuất) cũng được, không cần sửa cột. Dùng khi site chặn REST API nên không nối trực tiếp được. File mới <b>thay toàn bộ</b> danh sách hiện tại; nếu file có lỗi thì giữ nguyên danh sách cũ.
          </Typography.Paragraph>
          <Upload accept=".csv" showUploadList={false} maxCount={1} beforeUpload={send("/admin/products", (r) => `Đã nạp ${r.products} sản phẩm`)}>
            <Button icon={<UploadOutlined />}>Tải CSV sản phẩm</Button>
          </Upload>
        </section>
      </main>
    </AdminShell>
  );
}
