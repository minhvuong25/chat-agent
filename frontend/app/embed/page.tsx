"use client";

import React, { useEffect, useState } from "react";
import { Button, ConfigProvider, Tooltip } from "antd";
import { CloseOutlined, PlusOutlined, ShopOutlined } from "@ant-design/icons";
import { v4 as uuidv4 } from "uuid";
import ChatComponent from "../chat/components/ChatComponent";
import HandoffButton from "../components/HandoffButton";
import { LayoutContext } from "../layout-context";
import { clearAuth, getToken, guestLogin, setSession, tokenClaims } from "../auth";
import { getPage, onPage, setPage } from "../pageContext";
import { getBrand, setBrand } from "../brand";

const THREAD_KEY = "embedThreadId";
const API = process.env.NEXT_PUBLIC_API_BASE_URL;

/**
 * Chat screen shown inside the website widget's iframe.
 * ?shop=<key> says which shop (tenant) this chat belongs to. The host page may pass a signed customer token in the
 * URL hash (#t=...&n=...); a hash is never sent to the server, so we move it into localStorage and strip it from the
 * address bar. Without a token the visitor chats as an anonymous guest of that shop.
 */
export default function Embed() {
  const [ready, setReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [enabled, setEnabled] = useState(true);
  const [agentId, setAgentId] = useState("shop-assistant");
  const [currentThreadId, setCurrentThreadId] = useState<string | null>(null);
  const [pageTitle, setPageTitle] = useState("");
  const threadKey = React.useRef(THREAD_KEY);  // localStorage key of this shop's conversation id

  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("shop") || "";
    const shop = /^[a-z0-9-]{1,40}$/.test(q) ? q : "default";
    const h = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    (async () => {
      try {  // name, colour, greeting of this shop; the defaults stay if the backend does not answer
        const r = await fetch(`${API}/public/shop/${shop}`);
        if (r.ok) {
          const b = await r.json();
          setBrand({ name: b.name, botName: b.bot_name || "", color: b.color || "", greeting: b.greeting || "",
                     suggestions: b.suggestions || [], contacts: b.contacts || [] });
          setEnabled(!!b.enabled);
        }
      } catch { /* keep defaults */ }
      const t = h.get("t");
      if (t) {
        const c = tokenClaims(t);
        // a token only counts for the shop it was minted for
        if (c?.sub !== undefined && (c.shop || "default") === shop) setSession(t, { id: c.sub, name: h.get("n") || c.name || "" });
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
      // the chat origin's storage can be shared by several shops' widgets: never reuse another shop's token
      const cur = getToken();
      if (cur && (tokenClaims(cur)?.shop || "default") !== shop) clearAuth();
      setSignedIn(!!getToken() || (await guestLogin(shop)));
      const key = `${THREAD_KEY}:${shop}`;  // one stable conversation id per shop so the bot remembers earlier messages
      let id = localStorage.getItem(key);
      if (!id) { id = uuidv4(); localStorage.setItem(key, id); }
      setCurrentThreadId(id);
      threadKey.current = key;
      setReady(true);
    })();
    // focus inside the iframe never reaches the host page, so forward Escape to it
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") window.parent.postMessage({ type: "shopchat:close" }, "*"); };
    document.addEventListener("keydown", onKey);
    // the host page tells us which page the visitor is on (only our parent window may)
    const onMsg = (e: MessageEvent) => {
      if (e.source === window.parent && e.data?.type === "shopchat:page") setPage({ url: e.data.url, title: e.data.title, text: e.data.text });
    };
    window.addEventListener("message", onMsg);
    window.parent.postMessage({ type: "shopchat:ready" }, "*");
    const off = onPage(() => setPageTitle(getPage().title));
    return () => { document.removeEventListener("keydown", onKey); window.removeEventListener("message", onMsg); off(); };
  }, []);

  const newChat = () => {
    const id = uuidv4();
    localStorage.setItem(threadKey.current, id);
    setCurrentThreadId(id);
  };
  const close = () => window.parent.postMessage({ type: "shopchat:close" }, "*");

  if (!ready) return null;

  const brand = getBrand();
  const accent = brand.color
    ? ({ "--lagoon": brand.color, "--lagoon-soft": `color-mix(in srgb, ${brand.color} 12%, white)` } as React.CSSProperties)
    : {};

  return (
    <ConfigProvider theme={brand.color ? { token: { colorPrimary: brand.color } } : undefined}>
      <LayoutContext.Provider value={{ agentId, setAgentId, currentThreadId: currentThreadId as string, setCurrentThreadId: setCurrentThreadId as any }}>
        <div style={{ ["--bar" as any]: pageTitle ? "32px" : "0px", ...accent }}>
          <header className="h-[60px] bg-white border-b flex items-center gap-3 px-4" style={{ borderColor: "var(--line)" }}>
            <span className="w-8 h-8 rounded-lg flex items-center justify-center text-[16px] text-white shrink-0" style={{ background: "var(--lagoon)" }}><ShopOutlined /></span>
            <div className="leading-tight min-w-0">
              <div className="font-bold text-[15px] truncate">{brand.botName || brand.name}</div>
              <div className="text-[12px] truncate" style={{ color: "var(--slate)" }}>{brand.botName ? `Trợ lý AI của ${brand.name}` : "Trợ lý AI"}</div>
            </div>
            <div className="ml-auto flex items-center gap-1">
              {signedIn && enabled && <HandoffButton threadId={currentThreadId} />}
              {signedIn && enabled && (
                <Tooltip title="Cuộc trò chuyện mới">
                  <Button type="text" aria-label="Cuộc trò chuyện mới" icon={<PlusOutlined />} onClick={newChat} />
                </Tooltip>
              )}
              <Tooltip title="Đóng">
                <Button type="text" aria-label="Đóng khung chat" icon={<CloseOutlined />} onClick={close} />
              </Tooltip>
            </div>
          </header>
          {pageTitle && (
            <div className="h-8 px-4 flex items-center gap-1.5 text-[12.5px] border-b min-w-0" style={{ borderColor: "var(--line)", color: "var(--slate)" }}>
              <span className="shrink-0">Đang xem:</span>
              <span className="font-semibold truncate" style={{ color: "var(--lagoon)" }} title={pageTitle}>{pageTitle}</span>
            </div>
          )}
          {!enabled ? (
            <div className="p-6 text-center" style={{ color: "var(--slate)" }}>
              <p className="font-semibold" style={{ color: "var(--ink)" }}>Trợ lý đang tạm ngưng.</p>
              <p className="mt-1 text-[13.5px]">Bạn vui lòng liên hệ trực tiếp với {brand.name}.</p>
            </div>
          ) : signedIn ? (
            <ChatComponent key={currentThreadId} threadId={currentThreadId || ""} />
          ) : (
            <div className="p-6 text-center" style={{ color: "var(--slate)" }}>
              <p className="font-semibold" style={{ color: "var(--ink)" }}>Vui lòng đăng nhập trên website để trò chuyện.</p>
              <p className="mt-1 text-[13.5px]">Sau khi đăng nhập, mở lại khung chat này.</p>
            </div>
          )}
        </div>
      </LayoutContext.Provider>
    </ConfigProvider>
  );
}
