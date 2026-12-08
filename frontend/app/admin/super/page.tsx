"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, Form, Input, InputNumber, Modal, Popconfirm, Switch, Table, Tag, Typography, message } from "antd";
import { CopyOutlined, EditOutlined, KeyOutlined, LockOutlined, LogoutOutlined, PlusOutlined, ToolOutlined } from "@ant-design/icons";
import { clearSuperToken, getSuperToken, superCall, superLogin } from "./superApi";

type Shop = { key: string; name: string; domains: string[]; daily_limit: number; active: boolean; bot_name: string; today_messages: number; messages: number; tokens: number };
type Created = { key: string; secret?: string; admin_password?: string; password?: string };

const snippetFor = (key: string) => `<script src="${window.location.origin}/widget.js" data-shop="${key}"></script>`;
const copy = async (t: string) => { try { await navigator.clipboard.writeText(t); message.success("Đã chép"); } catch { message.error("Không chép được"); } };

function Login({ onDone }: { onDone: () => void }) {
  const [pw, setPw] = useState("");
  const [loading, setLoading] = useState(false);
  const submit = async () => {
    setLoading(true);
    try { await superLogin(pw); onDone(); } catch (e: any) { message.error(e.message); } finally { setLoading(false); }
  };
  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <Card className="w-full max-w-sm" style={{ borderRadius: 16 }}>
        <div className="text-center mb-4">
          <span className="w-12 h-12 rounded-2xl inline-flex items-center justify-center text-[22px] text-white" style={{ background: "var(--ink)" }}><ToolOutlined /></span>
          <h1 className="mt-3 text-[20px] font-bold">Quản trị tổng</h1>
        </div>
        <Typography.Paragraph type="secondary">Dành cho nhà cung cấp dịch vụ: tạo shop, gắn website, đặt hạn mức.</Typography.Paragraph>
        <Input.Password prefix={<LockOutlined />} value={pw} autoFocus placeholder="Mật khẩu quản trị tổng" onChange={(e) => setPw(e.target.value)} onPressEnter={submit} />
        <Button type="primary" block className="mt-4" loading={loading} onClick={submit}>Đăng nhập</Button>
      </Card>
    </div>
  );
}

export default function Super() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [rows, setRows] = useState<Shop[]>([]);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState<Shop | null>(null);
  const [creating, setCreating] = useState(false);
  const [secrets, setSecrets] = useState<Created | null>(null);
  const [form] = Form.useForm();

  useEffect(() => { setAuthed(!!getSuperToken()); }, []);
  const load = useCallback(async () => {
    setLoading(true);
    try { setRows(await superCall<Shop[]>("GET", "/shops")); } catch { /* handled in superCall */ } finally { setLoading(false); }
  }, []);
  useEffect(() => { if (authed) load(); }, [authed, load]);

  if (authed === null) return null;
  if (!authed) return <Login onDone={() => setAuthed(true)} />;

  const openForm = (s: Shop | null) => {
    setEditing(s); setCreating(!s);
    form.setFieldsValue(s ? { name: s.name, domains: s.domains.join("\n"), daily_limit: s.daily_limit } : { key: "", name: "", domains: "", daily_limit: 0 });
  };
  const submit = async () => {
    const v = await form.validateFields();
    try {
      if (creating) {
        const r = await superCall<Created>("POST", "/shops", { key: v.key, name: v.name, domains: v.domains || "", daily_limit: v.daily_limit || 0 });
        setSecrets(r); message.success("Đã tạo shop");
      } else if (editing) {
        await superCall("PUT", `/shops/${editing.key}`, { name: editing.key === "default" ? undefined : v.name, domains: v.domains || "", daily_limit: v.daily_limit || 0 });
        message.success("Đã lưu");
      }
      setEditing(null); setCreating(false); load();
    } catch (e: any) { message.error(e.message); }
  };
  const toggle = async (s: Shop, active: boolean) => {
    try { await superCall("PUT", `/shops/${s.key}`, { active }); load(); } catch (e: any) { message.error(e.message); }
  };
  const rotate = async (s: Shop, what: "password" | "secret") => {
    try { const r = await superCall<{ password?: string; secret?: string }>("POST", `/shops/${s.key}/rotate`, { what }); setSecrets({ key: s.key, ...(what === "password" ? { password: r.password } : { secret: r.secret }) }); }
    catch (e: any) { message.error(e.message); }
  };

  return (
    <div className="min-h-screen">
      <header className="bg-white border-b" style={{ borderColor: "var(--line)" }}>
        <div className="max-w-6xl mx-auto px-4 py-3 flex items-center gap-3">
          <span className="w-8 h-8 rounded-lg flex items-center justify-center text-white" style={{ background: "var(--ink)" }}><ToolOutlined /></span>
          <div className="leading-tight"><div className="font-bold text-[15px]">Quản trị tổng</div><div className="text-[12px]" style={{ color: "var(--slate)" }}>Các shop đang dùng trợ lý AI</div></div>
          <Button className="ml-auto" icon={<LogoutOutlined />} onClick={() => { clearSuperToken(); setAuthed(false); }}>Đăng xuất</Button>
        </div>
      </header>
      <main className="max-w-6xl mx-auto p-4 md:p-6">
        <div className="flex items-center mb-3">
          <Typography.Title level={3} className="!m-0">Danh sách shop</Typography.Title>
          <Button type="primary" className="ml-auto" icon={<PlusOutlined />} onClick={() => openForm(null)}>Tạo shop mới</Button>
        </div>
        <div className="bg-white border rounded-2xl p-4" style={{ borderColor: "var(--line)" }}>
          <Table<Shop> rowKey="key" loading={loading} dataSource={rows} pagination={false} scroll={{ x: 1080 }}
            columns={[
              { title: "Shop", width: 200, render: (_: unknown, s: Shop) => <div><div className="font-semibold">{s.name}</div><div className="mono text-[12px]" style={{ color: "var(--slate)" }}>{s.key}</div></div> },
              { title: "Website được nhúng", render: (_: unknown, s: Shop) => s.domains.length ? s.domains.map((d) => <Tag key={d} className="mono">{d}</Tag>) : <Tag color="warning">chưa có</Tag> },
              { title: "Hôm nay", width: 130, render: (_: unknown, s: Shop) => <span>{s.today_messages}{s.daily_limit ? ` / ${s.daily_limit}` : ""}</span> },
              { title: "30 ngày", width: 100, dataIndex: "messages" },
              { title: "Token (30 ngày)", width: 130, dataIndex: "tokens", render: (v: number) => v ? v.toLocaleString("vi-VN") : <Typography.Text type="secondary">chưa đo</Typography.Text> },
              { title: "Bật", width: 70, render: (_: unknown, s: Shop) => <Switch checked={s.active} aria-label={`Bật tắt ${s.name}`} onChange={(v) => toggle(s, v)} /> },
              { title: "", width: 330, render: (_: unknown, s: Shop) => (
                <div className="flex gap-1 flex-wrap">
                  <Button size="small" icon={<EditOutlined />} onClick={() => openForm(s)}>Sửa</Button>
                  <Button size="small" icon={<CopyOutlined />} onClick={() => copy(snippetFor(s.key))}>Mã nhúng</Button>
                  {s.key !== "default" && (
                    <Popconfirm title="Đặt lại mật khẩu admin của shop này?" okText="Đặt lại" cancelText="Huỷ" onConfirm={() => rotate(s, "password")}>
                      <Button size="small" icon={<KeyOutlined />}>Đặt lại MK</Button>
                    </Popconfirm>)}
                </div>) },
            ]} />
        </div>
        <Typography.Paragraph type="secondary" className="!mt-3 text-[13px]">
          Mỗi shop có dữ liệu, tài liệu, hội thoại và mật khẩu admin riêng. Shop “default” lấy cấu hình từ file .env. Hạn mức 0 là không giới hạn.
        </Typography.Paragraph>
      </main>

      <Modal open={creating || !!editing} title={creating ? "Tạo shop mới" : `Sửa ${editing?.name}`} okText={creating ? "Tạo" : "Lưu"} cancelText="Huỷ"
             onOk={submit} onCancel={() => { setEditing(null); setCreating(false); }} destroyOnClose forceRender>
        <Form form={form} layout="vertical">
          {creating && <Form.Item name="key" label="Mã shop" extra="Chữ thường, số và dấu gạch ngang (2-39 ký tự). Không đổi được sau này." rules={[{ required: true, pattern: /^[a-z0-9][a-z0-9-]{1,38}$/, message: "Mã không hợp lệ" }]}><Input placeholder="vd: viet-nam-solar" autoCapitalize="none" /></Form.Item>}
          {editing?.key !== "default" && <Form.Item name="name" label="Tên shop" rules={[{ required: true, message: "Nhập tên shop" }]}><Input /></Form.Item>}
          <Form.Item name="domains" label="Website được nhúng khung chat" extra="Mỗi dòng một địa chỉ, đúng cả http hoặc https, ví dụ https://vietnamsolar.vn (có thể dùng https://*.tenmien.vn)."><Input.TextArea rows={3} placeholder={"https://tenmien.vn\nhttps://www.tenmien.vn"} /></Form.Item>
          <Form.Item name="daily_limit" label="Hạn mức tin nhắn mỗi ngày" extra="0 là không giới hạn. Hết hạn mức, bot báo khách quay lại vào ngày mai."><InputNumber min={0} className="!w-40" /></Form.Item>
        </Form>
      </Modal>

      <Modal open={!!secrets} title="Lưu lại ngay, chỉ hiện một lần" footer={<Button type="primary" onClick={() => setSecrets(null)}>Đã lưu</Button>} onCancel={() => setSecrets(null)}>
        {secrets && (
          <div className="space-y-3 text-[14px]">
            <div>Shop: <b className="mono">{secrets.key}</b></div>
            {(secrets.admin_password || secrets.password) && <div>Mật khẩu admin của shop:
              <div className="mono p-2 rounded-lg mt-1 flex items-center" style={{ background: "var(--mist)" }}>{secrets.admin_password || secrets.password}
                <Button className="ml-auto" size="small" icon={<CopyOutlined />} aria-label="Chép" onClick={() => copy((secrets.admin_password || secrets.password) as string)} /></div></div>}
            {secrets.secret && <div>Khóa ký token (cho backend website của khách, nếu khách đăng nhập tài khoản thật):
              <div className="mono p-2 rounded-lg mt-1 break-all" style={{ background: "var(--mist)" }}>{secrets.secret}</div></div>}
            {secrets.admin_password && <div>Đoạn mã nhúng vào website:
              <pre className="mono text-[12px] p-2 rounded-lg mt-1 overflow-x-auto" style={{ background: "var(--mist)" }}>{snippetFor(secrets.key)}</pre></div>}
            <Alert type="info" showIcon message={<>Khách đăng nhập admin tại <span className="mono">/admin</span> bằng mã shop <b>{secrets.key}</b> và mật khẩu trên.</>} />
          </div>)}
      </Modal>
    </div>
  );
}
