"use client";

import React, { useEffect, useState } from "react";
import { Alert, Button, Input, Tag, Typography, message } from "antd";
import { CopyOutlined, SaveOutlined } from "@ant-design/icons";
import AdminShell from "../Shell";
import NotifyCard from "./NotifyCard";
import { adminGet, adminPut } from "../api";

type Cfg = {
  bot_name: string; color: string; greeting: string; persona: string; suggestions: string; contacts: string;
  domains: string[]; daily_limit: number; active: boolean; today_messages: number; messages: number;
  shop: string; shop_name: string;
};

export default function Settings() {
  const [cfg, setCfg] = useState<Cfg | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => { adminGet<Cfg>("/admin/config").then(setCfg).catch(() => {}); }, []);
  if (!cfg) return <AdminShell active="settings"><main className="max-w-3xl mx-auto p-6" /></AdminShell>;

  const set = (k: keyof Cfg, v: string) => setCfg({ ...cfg, [k]: v });
  const save = async () => {
    setSaving(true);
    try {
      await adminPut("/admin/config", { bot_name: cfg.bot_name, color: cfg.color, greeting: cfg.greeting, persona: cfg.persona, suggestions: cfg.suggestions, contacts: cfg.contacts });
      message.success("Đã lưu. Khung chat cập nhật trong vòng một phút.");
    } catch (e: any) { message.error(e.message); } finally { setSaving(false); }
  };
  const snippet = `<script src="${typeof window !== "undefined" ? window.location.origin : ""}/widget.js" data-shop="${cfg.shop}"></script>`;
  const copy = async () => { try { await navigator.clipboard.writeText(snippet); message.success("Đã chép đoạn mã"); } catch { message.error("Không chép được, hãy bôi đen và chép tay"); } };
  const card = "bg-white border rounded-2xl p-4 md:p-5 mb-4";
  const label = "block text-[13.5px] font-medium mb-1";

  return (
    <AdminShell active="settings">
      <main className="max-w-3xl mx-auto p-4 md:p-6">
        <Typography.Title level={3} className="!mb-1">Giao diện và tính cách của bot</Typography.Title>
        <Typography.Paragraph type="secondary">Những gì khách nhìn thấy trong khung chat trên website của bạn.</Typography.Paragraph>

        {!cfg.active && <Alert className="!mb-4" type="warning" showIcon message="Trợ lý của shop đang bị tạm ngưng. Hãy liên hệ nhà cung cấp dịch vụ." />}

        <section className={card} style={{ borderColor: "var(--line)" }}>
          <label className={label} htmlFor="bn">Tên bot</label>
          <Input id="bn" value={cfg.bot_name} maxLength={60} placeholder={`Để trống: dùng tên shop (${cfg.shop_name})`} onChange={(e) => set("bot_name", e.target.value)} />
          <label className={`${label} mt-4`} htmlFor="col">Màu chủ đạo</label>
          <div className="flex items-center gap-3">
            <input id="col" type="color" value={cfg.color || "#0E7C86"} onChange={(e) => set("color", e.target.value.toUpperCase())}
                   aria-label="Chọn màu" className="w-12 h-9 p-0 border rounded cursor-pointer" style={{ borderColor: "var(--line)" }} />
            <Input className="!w-32 mono" value={cfg.color} maxLength={7} placeholder="#0E7C86" onChange={(e) => set("color", e.target.value)} />
            {cfg.color && <Button type="link" onClick={() => set("color", "")}>Dùng màu mặc định</Button>}
          </div>
          <label className={`${label} mt-4`} htmlFor="gr">Lời chào ở màn hình đầu</label>
          <Input id="gr" value={cfg.greeting} maxLength={200} placeholder="Ví dụ: Chào bạn, mình có thể giúp gì về điện mặt trời?" onChange={(e) => set("greeting", e.target.value)} />
          <label className={`${label} mt-4`} htmlFor="sg">Câu hỏi gợi ý (mỗi dòng một câu, tối đa 4)</label>
          <Input.TextArea id="sg" rows={4} value={cfg.suggestions} placeholder={"Giá hệ 5kWp là bao nhiêu?\nBảo hành bao lâu?"} onChange={(e) => set("suggestions", e.target.value)} />
          <Typography.Paragraph type="secondary" className="!mt-1 !mb-0 text-[12.5px]">Hiện ở màn hình đầu để khách bấm. Để trống thì dùng các gợi ý chung của cửa hàng.</Typography.Paragraph>
          <label className={`${label} mt-4`} htmlFor="ct">Liên hệ nhanh (mỗi dòng: Tên | Số hoặc nội dung | Liên kết, tối đa 4)</label>
          <Input.TextArea id="ct" rows={3} value={cfg.contacts} placeholder={"Tư vấn Zalo | 0886060660 | https://zalo.me/0886060660\nHỗ trợ kỹ thuật | 0945746764"} onChange={(e) => set("contacts", e.target.value)} />
          <Typography.Paragraph type="secondary" className="!mt-1 !mb-0 text-[12.5px]">Liên kết có thể bỏ trống: nếu là số điện thoại, khách bấm vào sẽ gọi luôn.</Typography.Paragraph>
          <label className={`${label} mt-4`} htmlFor="pe">Hướng dẫn thêm cho bot</label>
          <Input.TextArea id="pe" rows={5} value={cfg.persona} maxLength={1500}
            placeholder="Ví dụ: Xưng em, gọi khách là anh/chị. Luôn gợi ý khách để lại số điện thoại để được báo giá chi tiết."
            onChange={(e) => set("persona", e.target.value)} />
          <Typography.Paragraph type="secondary" className="!mt-2 !mb-0 text-[13px]">
            Chỉ chỉnh giọng điệu và chủ đề. Bot vẫn không được bịa giá, số điện thoại hay chính sách, và không lộ dữ liệu khách.
          </Typography.Paragraph>
          <Button type="primary" className="mt-4" icon={<SaveOutlined />} loading={saving} onClick={save}>Lưu</Button>
        </section>

        <NotifyCard />

        <section className={card} style={{ borderColor: "var(--line)" }}>
          <h2 className="text-[15px] font-semibold mb-2">Gắn vào website</h2>
          <Typography.Paragraph type="secondary" className="text-[13.5px]">
            Dán đoạn mã này trước thẻ đóng body của website (WordPress: dùng plugin “Insert Headers and Footers” hoặc chèn vào footer của giao diện).
          </Typography.Paragraph>
          <pre className="mono text-[12.5px] p-3 rounded-lg overflow-x-auto" style={{ background: "var(--mist)" }}>{snippet}</pre>
          <Button icon={<CopyOutlined />} onClick={copy}>Chép đoạn mã</Button>
          <div className="mt-4 text-[13.5px]">
            <div className="mb-1" style={{ color: "var(--slate)" }}>Website được phép gắn khung chat:</div>
            {cfg.domains.length ? cfg.domains.map((d) => <Tag key={d} className="mono">{d}</Tag>) : <Tag color="warning">Chưa có website nào</Tag>}
            <div className="mt-1 text-[12.5px]" style={{ color: "var(--slate)" }}>Muốn thêm hoặc bớt website, hãy nhờ nhà cung cấp dịch vụ.</div>
          </div>
        </section>

        <section className={card} style={{ borderColor: "var(--line)" }}>
          <h2 className="text-[15px] font-semibold mb-1">Lượt dùng</h2>
          <div className="text-[14px]">
            Hôm nay: <b>{cfg.today_messages}</b>{cfg.daily_limit ? <> / {cfg.daily_limit} tin nhắn</> : " tin nhắn (không giới hạn)"}
            <span className="mx-3" style={{ color: "var(--line)" }}>|</span>
            30 ngày qua: <b>{cfg.messages}</b> tin nhắn
          </div>
        </section>
      </main>
    </AdminShell>
  );
}
