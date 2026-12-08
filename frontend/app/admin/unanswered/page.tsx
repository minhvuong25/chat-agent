"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Button, Empty, Form, Input, Modal, Popconfirm, Segmented, Space, Table, Tag, Typography, message } from "antd";
import { BookOutlined, CloseOutlined, DislikeFilled, ExclamationCircleOutlined, SearchOutlined } from "@ant-design/icons";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import AdminShell from "../Shell";
import { adminGet, adminPost } from "../api";

type Row = { run_id: string; created: string; customer: string; question: string; answer: string; reason: string; down: boolean; miss: boolean; error: string };
const fmt = (s: string) => new Date(s).toLocaleString("vi-VN");

export default function Unanswered() {
  const [status, setStatus] = useState<"open" | "resolved">("open");
  const [rows, setRows] = useState<Row[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [target, setTarget] = useState<Row | null>(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm<{ question: string; answer: string }>();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const d = await adminGet<{ total: number; items: Row[] }>(`/admin/unanswered?status=${status}&page=${page}`);
      setRows(d.items); setTotal(d.total);
    } finally { setLoading(false); }
  }, [status, page]);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const openFaq = (r: Row) => { setTarget(r); form.setFieldsValue({ question: r.question, answer: "" }); };

  const saveFaq = async () => {
    const v = await form.validateFields();
    setSaving(true);
    try {
      await adminPost(`/admin/unanswered/${target!.run_id}/resolve`, { action: "add_faq", question: v.question, answer: v.answer });
      message.success("Đã thêm vào kiến thức. Bot sẽ dùng câu trả lời này từ lần hỏi sau.");
      setTarget(null); load();
    } catch (e: any) { message.error(e.message); } finally { setSaving(false); }
  };
  const dismiss = async (r: Row) => {
    try { await adminPost(`/admin/unanswered/${r.run_id}/resolve`, { action: "dismiss" }); load(); }
    catch (e: any) { message.error(e.message); }
  };

  return (
    <AdminShell active="unanswered">
      <main className="max-w-6xl mx-auto p-4 md:p-6">
        <Typography.Title level={3} className="!mb-1">Chưa trả lời</Typography.Title>
        <Typography.Paragraph type="secondary">
          Những câu khách chấm chưa tốt, bot không tìm thấy thông tin, hoặc gặp lỗi. Thêm câu trả lời đúng để bot nhớ cho lần sau.
        </Typography.Paragraph>

        <div className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Segmented className="mb-4" value={status} onChange={(v) => { setStatus(v as any); setPage(1); }}
            options={[{ label: "Cần xem", value: "open" }, { label: "Đã xử lý", value: "resolved" }]} />
          <Table<Row>
            rowKey="run_id" loading={loading} dataSource={rows} size="middle" scroll={{ x: 1000 }}
            pagination={{ current: page, pageSize: 20, total, showSizeChanger: false, onChange: setPage }}
            locale={{ emptyText: <Empty description={status === "open" ? "Không còn câu nào cần xem. Bot đang trả lời tốt." : "Chưa có câu nào được xử lý."} /> }}
            expandable={{ expandedRowRender: (r) => (
              <div className="md text-[14px]">
                <div className="text-[12px] mb-1" style={{ color: "var(--slate)" }}>Bot đã trả lời</div>
                {r.answer ? <ReactMarkdown remarkPlugins={[remarkGfm]}>{r.answer}</ReactMarkdown> : <Typography.Text type="secondary">(không có câu trả lời)</Typography.Text>}
              </div>) }}
            columns={[
              { title: "Câu hỏi của khách", dataIndex: "question", ellipsis: true },
              { title: "Lý do", width: 230, render: (_, r) => (
                <Space size={[4, 4]} wrap>
                  {r.down && <Tag icon={<DislikeFilled />} color="red">Chấm chưa tốt{r.reason ? `: ${r.reason}` : ""}</Tag>}
                  {r.miss && <Tag icon={<SearchOutlined />} color="orange">Không tìm thấy thông tin</Tag>}
                  {r.error && <Tag icon={<ExclamationCircleOutlined />} color="volcano">Lỗi</Tag>}
                </Space>) },
              { title: "Khách", dataIndex: "customer", width: 150 },
              { title: "Thời gian", dataIndex: "created", width: 180, render: fmt },
              ...(status === "open" ? [{ title: "", width: 300, fixed: "right" as const, render: (_: unknown, r: Row) => (
                <Space>
                  <Button type="primary" size="small" icon={<BookOutlined />} onClick={() => openFaq(r)}>Thêm câu trả lời</Button>
                  <Popconfirm title="Bỏ qua câu này?" description="Câu này sẽ chuyển sang Đã xử lý." okText="Bỏ qua" cancelText="Hủy" onConfirm={() => dismiss(r)}>
                    <Button size="small" icon={<CloseOutlined />}>Bỏ qua</Button>
                  </Popconfirm>
                </Space>) }] : []),
            ]}
          />
        </div>
      </main>

      <Modal open={!!target} title="Thêm vào kiến thức" okText="Lưu câu trả lời" cancelText="Hủy" confirmLoading={saving}
             onOk={saveFaq} onCancel={() => setTarget(null)} destroyOnClose>
        <Form form={form} layout="vertical" requiredMark={false}>
          <Form.Item name="question" label="Câu hỏi" rules={[{ required: true, message: "Nhập câu hỏi" }]}>
            <Input maxLength={300} />
          </Form.Item>
          <Form.Item name="answer" label="Câu trả lời đúng" extra="Viết đúng như shop muốn nói với khách. Bot sẽ dựa vào nội dung này."
                     rules={[{ required: true, message: "Nhập câu trả lời" }]}>
            <Input.TextArea rows={5} maxLength={2000} />
          </Form.Item>
        </Form>
      </Modal>
    </AdminShell>
  );
}
