"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Button, DatePicker, Drawer, Empty, Input, Select, Space, Table, Tag, Typography } from "antd";
import {
  ClockCircleOutlined, CommentOutlined, DislikeFilled, DislikeOutlined, LikeFilled, LikeOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { adminGet, getAdminToken } from "../api";
import AdminShell from "../Shell";

type Item = { thread_key: string; customer: string; turns: number; title: string; first_at: string; last_at: string; ups: number; downs: number };
type Turn = { run_id: string; created: string; customer: string; question: string; answer: string; tools: string[]; latency_ms: number; model: string; feedback: number; feedback_note: string; error: string };
type Summary = { turns: number; conversations: number; ups: number; downs: number; avg_latency_ms: number; errors: number };

const fmt = (s: string) => new Date(s).toLocaleString("vi-VN");
const PAGE_SIZE = 20;

const Stat: React.FC<{ icon: React.ReactNode; label: string; value: React.ReactNode; note?: string; warn?: boolean }> = ({ icon, label, value, note, warn }) => (
  <div className="bg-white border rounded-2xl p-4 flex items-start gap-3" style={{ borderColor: "var(--line)" }}>
    <span className="w-10 h-10 rounded-xl flex items-center justify-center text-[18px] shrink-0"
          style={{ background: warn ? "#FDF0E6" : "var(--lagoon-soft)", color: warn ? "var(--brick)" : "var(--lagoon)" }}>{icon}</span>
    <div className="min-w-0">
      <div className="text-[12.5px]" style={{ color: "var(--slate)" }}>{label}</div>
      <div className="mono text-[22px] font-semibold leading-tight">{value}</div>
      {note && <div className="text-[12px]" style={{ color: "var(--slate)" }}>{note}</div>}
    </div>
  </div>
);

export default function Conversations() {
  const [items, setItems] = useState<Item[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [q, setQ] = useState("");
  const [feedback, setFeedback] = useState("any");
  const [range, setRange] = useState<[string, string] | null>(null);
  const [open, setOpen] = useState<Item | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [sum, setSum] = useState<Summary | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    const p = new URLSearchParams({ feedback, page: String(page), page_size: String(PAGE_SIZE) });
    if (q) p.set("q", q);
    if (range) { p.set("date_from", range[0]); p.set("date_to", range[1]); }
    try {
      const [d, s] = await Promise.all([
        adminGet<{ total: number; items: Item[] }>(`/admin/conversations?${p}`),
        adminGet<Summary>("/admin/summary"),
      ]);
      setItems(d.items); setTotal(d.total); setSum(s);
    } finally { setLoading(false); }
  }, [q, feedback, range, page]);

  useEffect(() => {
    if (!getAdminToken()) { window.location.href = "/admin"; return; }
    load().catch(() => {});
  }, [load]);

  const openThread = async (it: Item) => {
    setOpen(it); setTurns([]);
    setTurns(await adminGet<Turn[]>(`/admin/conversations/${encodeURIComponent(it.thread_key)}`));
  };
  const filtered = q !== "" || feedback !== "any" || range !== null;
  const reset = () => { setQ(""); setFeedback("any"); setRange(null); setPage(1); };
  const rated = (sum?.ups ?? 0) + (sum?.downs ?? 0);

  return (
    <AdminShell active="conversations">
      <main className="max-w-6xl mx-auto p-4 md:p-6">
        <div className="flex items-center justify-between mb-4">
          <Typography.Title level={3} className="!mb-0">Hội thoại</Typography.Title>
          <Button icon={<ReloadOutlined />} onClick={() => load()}>Tải lại</Button>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
          <Stat icon={<CommentOutlined />} label="Hội thoại" value={sum?.conversations ?? "–"} note={sum ? `${sum.turns} lượt hỏi` : undefined} />
          <Stat icon={<LikeOutlined />} label="Khách hài lòng" value={rated ? `${Math.round(((sum?.ups ?? 0) / rated) * 100)}%` : "–"} note={rated ? `${rated} đánh giá` : "Chưa có đánh giá"} />
          <Stat icon={<DislikeOutlined />} label="Đánh giá chưa tốt" value={sum?.downs ?? "–"} note="Nên xem lại các câu này" warn={(sum?.downs ?? 0) > 0} />
          <Stat icon={<ClockCircleOutlined />} label="Thời gian trả lời TB" value={sum ? `${(sum.avg_latency_ms / 1000).toFixed(1)}s` : "–"} note={sum && sum.errors ? `${sum.errors} lượt lỗi` : undefined} warn={(sum?.errors ?? 0) > 0} />
        </div>

        <div className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Space wrap className="mb-4">
            <Input.Search allowClear placeholder="Tìm trong câu hỏi, câu trả lời, tên khách" className="!w-72"
              onSearch={(v) => { setQ(v); setPage(1); }} />
            <Select value={feedback} className="!w-48" onChange={(v) => { setFeedback(v); setPage(1); }}
              options={[{ value: "any", label: "Mọi đánh giá" }, { value: "down", label: "Có đánh giá chưa tốt" }, { value: "up", label: "Có đánh giá tốt" }]} />
            <DatePicker.RangePicker placeholder={["Từ ngày", "Đến ngày"]} onChange={(_, s) => { setRange(s[0] && s[1] ? [s[0], s[1]] : null); setPage(1); }} />
            {filtered && <Button type="link" onClick={reset}>Xóa bộ lọc</Button>}
          </Space>

          <Table<Item>
            rowKey="thread_key" loading={loading} dataSource={items} size="middle" scroll={{ x: 700 }}
            onRow={(r) => ({ onClick: () => openThread(r), style: { cursor: "pointer" } })}
            pagination={{ current: page, pageSize: PAGE_SIZE, total, showSizeChanger: false, onChange: setPage }}
            locale={{ emptyText: (
              <Empty description={filtered ? "Không có hội thoại nào khớp bộ lọc. Thử bỏ bớt bộ lọc." : "Chưa có hội thoại nào. Khi khách chat với bot, hội thoại sẽ hiện ở đây."} />
            ) }}
            columns={[
              { title: "Khách", dataIndex: "customer", width: 160 },
              { title: "Câu hỏi đầu tiên", dataIndex: "title", ellipsis: true },
              { title: "Lượt", dataIndex: "turns", width: 70, align: "right" },
              { title: "Đánh giá", width: 120, render: (_, r) => (
                <Space size={4}>
                  {r.ups > 0 && <Tag icon={<LikeFilled />} color="green">{r.ups}</Tag>}
                  {r.downs > 0 && <Tag icon={<DislikeFilled />} color="red">{r.downs}</Tag>}
                </Space>) },
              { title: "Gần nhất", dataIndex: "last_at", width: 200, render: fmt },
            ]}
          />
        </div>
      </main>

      <Drawer open={!!open} onClose={() => setOpen(null)} width={640}
        title={open ? `${open.customer} · ${fmt(open.first_at)}` : ""}>
        {turns.map((t) => (
          <div key={t.run_id} className="mb-6">
            <div className="flex justify-end">
              <div className="rounded-2xl px-4 py-2.5 max-w-[85%] whitespace-pre-wrap text-white" style={{ background: "var(--ink)" }}>{t.question}</div>
            </div>
            <div className="bg-white border rounded-2xl p-3 mt-2 md" style={{ borderColor: "var(--line)" }}>
              {t.answer ? <ReactMarkdown remarkPlugins={[remarkGfm]}>{t.answer}</ReactMarkdown> : <Typography.Text type="secondary">(không có câu trả lời)</Typography.Text>}
            </div>
            <Space wrap size={[4, 4]} className="mt-2">
              {t.tools.map((x) => <Tag key={x}>{x}</Tag>)}
              <Typography.Text type="secondary">{(t.latency_ms / 1000).toFixed(1)}s · {t.model}</Typography.Text>
              {t.feedback === 1 && <Tag icon={<LikeFilled />} color="green">Tốt</Tag>}
              {t.feedback === -1 && <Tag icon={<DislikeFilled />} color="red">Chưa tốt{t.feedback_note ? `: ${t.feedback_note}` : ""}</Tag>}
              {t.error && <Tag color="volcano">Lỗi: {t.error}</Tag>}
            </Space>
          </div>
        ))}
      </Drawer>
    </AdminShell>
  );
}
