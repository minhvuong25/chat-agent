"use client";

import React, { useEffect, useState } from "react";
import { Badge, Button } from "antd";
import { BgColorsOutlined, CommentOutlined, CustomerServiceOutlined, FileTextOutlined, LogoutOutlined, PhoneOutlined, QuestionCircleOutlined, SettingOutlined, WarningOutlined } from "@ant-design/icons";
import { adminGet, clearAdminToken, getAdminToken } from "./api";
import { SHOP_NAME } from "../theme";

type Tab = "conversations" | "unanswered" | "handoffs" | "knowledge" | "clarifications" | "leads" | "settings";
const TABS: { key: Tab; label: string; href: string; icon: React.ReactNode }[] = [
  { key: "conversations", label: "Hội thoại", href: "/admin/conversations", icon: <CommentOutlined /> },
  { key: "unanswered", label: "Chưa trả lời", href: "/admin/unanswered", icon: <QuestionCircleOutlined /> },
  { key: "handoffs", label: "Yêu cầu hỗ trợ", href: "/admin/handoffs", icon: <CustomerServiceOutlined /> },
  { key: "leads", label: "Khách để lại SĐT", href: "/admin/leads", icon: <PhoneOutlined /> },
  { key: "clarifications", label: "Cần xác nhận", href: "/admin/clarifications", icon: <WarningOutlined /> },
  { key: "knowledge", label: "Tài liệu & sản phẩm", href: "/admin/knowledge", icon: <FileTextOutlined /> },
  { key: "settings", label: "Giao diện", href: "/admin/settings", icon: <BgColorsOutlined /> },
];

/** Header + navigation shared by every admin page. */
export default function AdminShell({ active, children }: { active: Tab; children: React.ReactNode }) {
  const [shopName, setShopName] = useState(SHOP_NAME);
  const [counts, setCounts] = useState<{ unanswered: number; handoffs: number; clar: number; leads: number }>({ unanswered: 0, handoffs: 0, clar: 0, leads: 0 });

  useEffect(() => {
    if (!getAdminToken()) { window.location.href = "/admin"; return; }
    adminGet<{ unanswered_open: number; handoffs_open: number; clarifications_open: number; leads_open: number; shop_name?: string }>("/admin/summary")
      .then((s) => { setCounts({ unanswered: s.unanswered_open, handoffs: s.handoffs_open, clar: s.clarifications_open, leads: s.leads_open }); if (s.shop_name) setShopName(s.shop_name); })
      .catch(() => {});
  }, [active]);

  const count = (k: Tab) => (k === "unanswered" ? counts.unanswered : k === "handoffs" ? counts.handoffs : k === "clarifications" ? counts.clar : k === "leads" ? counts.leads : 0);

  return (
    <div className="min-h-screen">
      <header className="bg-white border-b" style={{ borderColor: "var(--line)" }}>
        <div className="max-w-6xl mx-auto px-4 py-2 flex flex-wrap items-center gap-x-6 gap-y-1">
          <div className="flex items-center gap-3 h-[44px]">
            <span className="w-8 h-8 rounded-lg flex items-center justify-center text-white" style={{ background: "var(--lagoon)" }}><SettingOutlined /></span>
            <div className="leading-tight">
              <div className="font-bold text-[15px]">{shopName}</div>
              <div className="text-[12px]" style={{ color: "var(--slate)" }}>Quản trị trợ lý AI</div>
            </div>
          </div>
          <nav className="flex gap-1 order-3 md:order-none w-full md:w-auto" aria-label="Quản trị">
            {TABS.map((t) => (
              <a key={t.key} href={t.href} aria-current={t.key === active ? "page" : undefined}
                 className="px-3 py-2 rounded-lg text-[14px] font-medium inline-flex items-center gap-2"
                 style={t.key === active ? { background: "var(--lagoon-soft)", color: "var(--lagoon)" } : { color: "var(--slate)" }}>
                {t.icon}{t.label}
                {count(t.key) > 0 && <Badge count={count(t.key)} size="small" color="#B54708" />}
              </a>
            ))}
          </nav>
          <Button className="ml-auto" icon={<LogoutOutlined />} onClick={() => { clearAdminToken(); window.location.href = "/admin"; }}>Đăng xuất</Button>
        </div>
      </header>
      {children}
    </div>
  );
}
