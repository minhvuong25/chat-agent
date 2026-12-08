"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Alert, Button, Input, Popconfirm, Tag, Typography, message } from "antd";
import { DeleteOutlined, SaveOutlined, SendOutlined } from "@ant-design/icons";
import { adminGet, adminPost, adminPut } from "../api";

type Info = { telegram_set: boolean; telegram_chat: string; webhook_set: boolean; webhook_host: string; last_error: string };

/** Where this shop wants alerts (customer asks for staff, leaves a phone number). Secrets are write-only: never shown again. */
export default function NotifyCard() {
  const [info, setInfo] = useState<Info | null>(null);
  const [token, setToken] = useState("");
  const [chat, setChat] = useState("");
  const [hook, setHook] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const i = await adminGet<Info>("/admin/notify");
    setInfo(i); setChat(i.telegram_chat); setToken(""); setHook("");
  }, []);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try { await fn(); message.success(ok); await load(); } catch (e: any) { message.error(e.message); } finally { setBusy(false); }
  };
  const save = () => run(() => adminPut("/admin/notify", {
    telegram_token: token || undefined, telegram_chat: chat, webhook: hook || undefined,
  }), "Đã lưu kênh nhận thông báo");
  const test = async () => {
    setBusy(true);
    try {
      const r = await adminPost<{ ok: boolean; error: string }>("/admin/notify/test", {});
      r.ok ? message.success("Đã gửi tin thử, hãy kiểm tra Telegram hoặc kênh của bạn") : message.error(r.error || "Gửi không được");
      await load();
    } catch (e: any) { message.error(e.message); } finally { setBusy(false); }
  };
  const clear = () => run(() => adminPut("/admin/notify", { telegram_token: "", telegram_chat: "", webhook: "" }), "Đã tắt kênh nhận thông báo");

  if (!info) return null;
  const any = info.telegram_set || info.webhook_set;

  return (
    <section className="bg-white border rounded-2xl p-4 md:p-5 mb-4" style={{ borderColor: "var(--line)" }}>
      <h2 className="text-[15px] font-semibold mb-1">Nhận thông báo</h2>
      <Typography.Paragraph type="secondary" className="text-[13.5px]">
        Khi khách xin gặp nhân viên hoặc để lại số điện thoại, tin nhắn báo sẽ gửi tới đây ngay. Chưa cài thì thông báo chuyển về nhà cung cấp dịch vụ.
      </Typography.Paragraph>
      <div className="mb-3">
        {info.telegram_set && <Tag color="success">Telegram đã cài (chat {info.telegram_chat})</Tag>}
        {info.webhook_set && <Tag color="success">Webhook đã cài ({info.webhook_host})</Tag>}
        {!any && <Tag color="warning">Chưa cài kênh nào</Tag>}
      </div>
      {info.last_error && <Alert className="!mb-3" type="error" showIcon message={`Lần gửi gần nhất bị lỗi: ${info.last_error}`} />}

      <label className="block text-[13.5px] font-medium mb-1" htmlFor="tgt">Mã bot Telegram</label>
      <Input.Password id="tgt" value={token} autoComplete="off" placeholder={info.telegram_set ? "Đã lưu. Nhập mã mới nếu muốn đổi" : "123456789:AAE..."} onChange={(e) => setToken(e.target.value)} />
      <label className="block text-[13.5px] font-medium mb-1 mt-3" htmlFor="tgc">Chat ID Telegram</label>
      <Input id="tgc" value={chat} placeholder="Ví dụ 123456789 (nhóm thì bắt đầu bằng dấu -)" onChange={(e) => setChat(e.target.value)} />
      <Typography.Paragraph type="secondary" className="!mt-2 text-[12.5px]">
        Cách lấy: (1) Trong Telegram, nhắn @BotFather, gõ /newbot để tạo bot và nhận mã. (2) Nhắn một tin bất kỳ cho bot vừa tạo (hoặc thêm bot vào nhóm của bạn).
        (3) Nhắn @userinfobot để biết Chat ID của bạn (với nhóm, thêm @RawDataBot vào nhóm).
      </Typography.Paragraph>

      <label className="block text-[13.5px] font-medium mb-1 mt-2" htmlFor="wh">Hoặc webhook (Slack, Discord, n8n)</label>
      <Input.Password id="wh" value={hook} autoComplete="off" placeholder={info.webhook_set ? "Đã lưu. Nhập địa chỉ mới nếu muốn đổi" : "https://hooks.slack.com/..."} onChange={(e) => setHook(e.target.value)} />

      <div className="flex flex-wrap gap-2 mt-4">
        <Button type="primary" icon={<SaveOutlined />} loading={busy} onClick={save}>Lưu</Button>
        <Button icon={<SendOutlined />} loading={busy} disabled={!any} onClick={test}>Gửi tin thử</Button>
        {any && (
          <Popconfirm title="Tắt kênh nhận thông báo?" okText="Tắt" cancelText="Huỷ" onConfirm={clear}>
            <Button danger icon={<DeleteOutlined />}>Xoá kênh</Button>
          </Popconfirm>
        )}
      </div>
    </section>
  );
}
