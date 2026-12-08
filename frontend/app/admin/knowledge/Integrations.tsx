"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Button, Input, Popconfirm, Select, Table, Tag, Typography, message } from "antd";
import { DeleteOutlined, ReloadOutlined } from "@ant-design/icons";
import { adminDelete, adminGet, adminPost, adminPut } from "../api";

const box = { borderColor: "var(--line)" } as const;
const when = (s: string | null) => (s ? new Date(s).toLocaleString("vi-VN") : "chưa lần nào");

type Src = { id: string; url: string; status: "new" | "ok" | "error"; error: string; pages: number; last_fetched: string | null };

export function WebSources() {
  const [rows, setRows] = useState<Src[]>([]);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => setRows(await adminGet<Src[]>("/admin/web-sources")), []);
  useEffect(() => { load().catch(() => {}); }, [load]);
  // a source being read has status "new"; poll until it settles
  useEffect(() => {
    if (!rows.some((r) => r.status === "new")) return;
    const t = setTimeout(() => load().catch(() => {}), 3000);
    return () => clearTimeout(t);
  }, [rows, load]);

  const add = async () => {
    setBusy(true);
    try { await adminPost("/admin/web-sources", { url }); setUrl(""); await load(); message.info("Đang đọc trang, vài giây nữa sẽ có kết quả"); }
    catch (e: any) { message.error(e.message); } finally { setBusy(false); }
  };
  const act = (fn: () => Promise<unknown>) => async () => { try { await fn(); await load(); } catch (e: any) { message.error(e.message); } };

  return (
    <section className="bg-white border rounded-2xl p-4" style={box}>
      <Typography.Title level={4} className="!mb-1">Website của shop</Typography.Title>
      <Typography.Paragraph type="secondary">
        Dán địa chỉ trang hoặc sitemap.xml (tối đa 30 trang mỗi nguồn). Trợ lý đọc nội dung và giá trên trang, tự cập nhật mỗi ngày.
        Trang chỉ hiển thị bằng JavaScript có thể ít chữ.
      </Typography.Paragraph>
      <div className="flex gap-2 flex-wrap">
        <Input className="!w-[420px] max-w-full" value={url} placeholder="https://shop-cua-ban.vn/sitemap.xml" onChange={(e) => setUrl(e.target.value)} onPressEnter={add} />
        <Button type="primary" loading={busy} disabled={!url.trim()} onClick={add}>Thêm nguồn</Button>
      </div>
      <Table<Src> className="mt-4" rowKey="id" dataSource={rows} size="middle" pagination={false} scroll={{ x: 640 }}
        locale={{ emptyText: "Chưa có nguồn web nào." }}
        columns={[
          { title: "Địa chỉ", dataIndex: "url", ellipsis: true },
          { title: "Trạng thái", width: 190, render: (_: unknown, r: Src) => r.status === "ok" ? <Tag color="green">{r.pages} trang</Tag>
            : r.status === "new" ? <Tag color="blue">Đang đọc…</Tag> : <Typography.Text type="danger" className="text-[12.5px]">{r.error || "Lỗi"}</Typography.Text> },
          { title: "Lần đọc cuối", dataIndex: "last_fetched", width: 170, render: when },
          { title: "", width: 110, render: (_: unknown, r: Src) => (
            <div className="flex gap-1">
              <Button size="small" icon={<ReloadOutlined />} aria-label="Đọc lại" onClick={act(() => adminPost(`/admin/web-sources/${r.id}/refresh`, {}))} />
              <Popconfirm title="Xoá nguồn này và nội dung đã đọc?" okText="Xoá" cancelText="Huỷ" onConfirm={act(() => adminDelete(`/admin/web-sources/${r.id}`))}>
                <Button size="small" danger icon={<DeleteOutlined />} aria-label="Xoá nguồn" />
              </Popconfirm>
            </div>) },
        ]} />
    </section>
  );
}

type Conn = { platform: string; base_url: string; last_sync: string | null; last_status: string; last_count: number } | null;
const PLATFORMS: Record<string, { label: string; url: string; fields: [string, string][]; help: string }> = {
  woocommerce: { label: "WooCommerce", url: "https://shop-cua-ban.vn", fields: [["key", "Consumer key (ck_...)"], ["secret", "Consumer secret (cs_...)"]],
    help: "WooCommerce > Cài đặt > Nâng cao > REST API > Thêm khóa, quyền Chỉ đọc." },
  haravan: { label: "Haravan", url: "https://ten-shop.myharavan.com", fields: [["token", "Access token"]],
    help: "Tạo ứng dụng riêng (private app) với quyền đọc sản phẩm và tồn kho." },
  sapo: { label: "Sapo", url: "https://ten-shop.mysapo.net", fields: [["key", "API key"], ["secret", "API secret"]],
    help: "Cài đặt > Tài khoản > Ứng dụng riêng, quyền đọc sản phẩm và tồn kho." },
  shopify: { label: "Shopify", url: "https://ten-shop.myshopify.com", fields: [["token", "Admin API access token"]],
    help: "Settings > Apps > Develop apps, quyền read_products và read_inventory." },
};

export function PlatformConnector() {
  const [conn, setConn] = useState<Conn>(null);
  const [platform, setPlatform] = useState("woocommerce");
  const [base, setBase] = useState("");
  const [creds, setCreds] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { const c = await adminGet<Conn>("/admin/connector"); setConn(c); if (c) { setPlatform(c.platform); setBase(c.base_url); } }, []);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const P = PLATFORMS[platform];
  const run = async (fn: () => Promise<Conn>) => {
    setBusy(true);
    try { const c = await fn(); setConn(c); setCreds({}); c?.last_status === "ok" ? message.success(`Đã đồng bộ ${c.last_count} sản phẩm`) : message.error(c?.last_status || "Không đồng bộ được"); }
    catch (e: any) { message.error(e.message); } finally { setBusy(false); }
  };

  return (
    <section className="bg-white border rounded-2xl p-4" style={box}>
      <Typography.Title level={4} className="!mb-1">Kết nối nền tảng bán hàng</Typography.Title>
      <Typography.Paragraph type="secondary">
        Lấy giá và tồn kho trực tiếp từ nền tảng, tự đồng bộ mỗi giờ. Danh sách sản phẩm từ nền tảng sẽ thay danh sách đang có.
        Chỉ cần khóa API quyền đọc; khóa được mã hóa khi lưu và không hiển thị lại.
      </Typography.Paragraph>
      {conn && (
        <div className="mb-3 text-[13.5px]">
          Đang nối <Tag>{PLATFORMS[conn.platform]?.label}</Tag> {conn.base_url} · đồng bộ lần cuối: {when(conn.last_sync)} ·{" "}
          {conn.last_status === "ok" ? <Tag color="green">{conn.last_count} sản phẩm</Tag> : <Typography.Text type="danger">{conn.last_status}</Typography.Text>}
          <div className="mt-2 flex gap-2">
            <Button size="small" icon={<ReloadOutlined />} loading={busy} onClick={() => run(() => adminPost<Conn>("/admin/connector/sync", {}))}>Đồng bộ ngay</Button>
            <Popconfirm title="Ngắt kết nối? Sản phẩm hiện có được giữ lại." okText="Ngắt" cancelText="Huỷ" onConfirm={async () => { await adminDelete("/admin/connector"); setConn(null); }}>
              <Button size="small" danger>Ngắt kết nối</Button>
            </Popconfirm>
          </div>
        </div>
      )}
      <div className="grid gap-2 max-w-xl">
        <Select value={platform} onChange={(v) => { setPlatform(v); setCreds({}); }} options={Object.entries(PLATFORMS).map(([value, p]) => ({ value, label: p.label }))} />
        <Input value={base} placeholder={P.url} onChange={(e) => setBase(e.target.value)} />
        {P.fields.map(([k, label]) => <Input.Password key={k} value={creds[k] || ""} placeholder={label} onChange={(e) => setCreds({ ...creds, [k]: e.target.value })} autoComplete="off" />)}
        <Typography.Text type="secondary" className="text-[12.5px]">{P.help}</Typography.Text>
        <Button type="primary" loading={busy} disabled={!base.trim() || P.fields.some(([k]) => !creds[k])}
          onClick={() => run(() => adminPut<Conn>("/admin/connector", { platform, base_url: base, ...creds }))}>{conn ? "Lưu và đồng bộ lại" : "Kết nối và đồng bộ"}</Button>
      </div>
    </section>
  );
}

type Chan = { channel: "messenger" | "zalo"; configured: boolean; last_error: string; token_expires: string | null; webhook_path: string };
const API = process.env.NEXT_PUBLIC_API_BASE_URL;
const CHANNELS: Record<string, { label: string; fields: [string, string, boolean][]; steps: string }> = {
  messenger: { label: "Messenger (Facebook Page)", fields: [["app_secret", "App Secret của ứng dụng Facebook", true], ["page_token", "Page Access Token", true], ["verify_token", "Verify token (tự đặt, nhập giống bên Facebook)", false]],
    steps: "Facebook Developers > ứng dụng > Messenger > Webhooks: dán Callback URL bên dưới và Verify token, rồi đăng ký sự kiện messages cho Page." },
  zalo: { label: "Zalo Official Account", fields: [["app_id", "App ID", false], ["oa_secret", "Khóa bí mật của ứng dụng (Secret key)", true], ["access_token", "Access token của OA", true], ["refresh_token", "Refresh token (để tự làm mới, nên nhập)", true]],
    steps: "developers.zalo.me > ứng dụng > Webhook: dán URL bên dưới và bật sự kiện user_send_text. Có refresh token thì hệ thống tự làm mới access token trước khi hết hạn." },
};

export function ChatChannels() {
  const [rows, setRows] = useState<Chan[]>([]);
  const [vals, setVals] = useState<Record<string, Record<string, string>>>({});
  const [busy, setBusy] = useState("");
  const load = useCallback(async () => setRows(await adminGet<Chan[]>("/admin/channels")), []);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const save = async (ch: string) => {
    setBusy(ch);
    try { await adminPut(`/admin/channels/${ch}`, vals[ch] || {}); setVals({ ...vals, [ch]: {} }); await load(); message.success("Đã lưu"); }
    catch (e: any) { message.error(e.message); } finally { setBusy(""); }
  };

  return (
    <section className="bg-white border rounded-2xl p-4" style={box}>
      <Typography.Title level={4} className="!mb-1">Kênh chat (Messenger, Zalo)</Typography.Title>
      <Typography.Paragraph type="secondary">
        Trợ lý trả lời khách ngay trên Page hoặc Zalo OA của shop. Mỗi shop có địa chỉ webhook riêng; thông tin đăng nhập được mã hóa và không hiển thị lại.
      </Typography.Paragraph>
      <div className="grid gap-4 md:grid-cols-2">
        {rows.map((r) => { const d = CHANNELS[r.channel]; const url = `${API}${r.webhook_path}`; return (
          <div key={r.channel} className="border rounded-xl p-3" style={box}>
            <div className="font-semibold mb-1">{d.label} {r.configured ? <Tag color="green">Đã cấu hình</Tag> : <Tag>Chưa cấu hình</Tag>}</div>
            {r.last_error && <Typography.Text type="danger" className="block text-[12.5px] mb-1">{r.last_error}</Typography.Text>}
            <div className="text-[12.5px] mb-2" style={{ color: "var(--slate)" }}>{d.steps}</div>
            <Input readOnly value={url} className="mb-2 mono" onFocus={(e) => e.target.select()} aria-label={`Webhook URL ${d.label}`} />
            <div className="grid gap-2">
              {d.fields.map(([k, label, secret]) => {
                const P = secret ? Input.Password : Input;
                return <P key={k} placeholder={label} autoComplete="off" value={vals[r.channel]?.[k] || ""}
                  onChange={(e) => setVals({ ...vals, [r.channel]: { ...vals[r.channel], [k]: e.target.value } })} />;
              })}
              <div className="flex gap-2">
                <Button type="primary" loading={busy === r.channel} onClick={() => save(r.channel)}>{r.configured ? "Cập nhật" : "Lưu"}</Button>
                {r.configured && <Popconfirm title="Xoá cấu hình kênh này?" okText="Xoá" cancelText="Huỷ" onConfirm={async () => { await adminDelete(`/admin/channels/${r.channel}`); load(); }}><Button danger>Xoá</Button></Popconfirm>}
              </div>
            </div>
          </div>); })}
      </div>
    </section>
  );
}
