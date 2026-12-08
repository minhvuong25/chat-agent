"use client";

import React, { useEffect, useState } from "react";
import { Button, Tooltip } from "antd";
import { CloseOutlined, PlusOutlined, ShopOutlined } from "@ant-design/icons";
import { v4 as uuidv4 } from "uuid";
import ChatComponent from "../chat/components/ChatComponent";
import HandoffButton from "../components/HandoffButton";
import { LayoutContext } from "../layout-context";
import { getToken, guestLogin, setSession, tokenClaims } from "../auth";
import { getPage, onPage, setPage } from "../pageContext";
import { SHOP_NAME } from "../theme";

const THREAD_KEY = "embedThreadId";

/**
 * Chat screen shown inside the website widget's iframe.
 * The host page passes the customer's signed token in the URL hash (#t=...&n=...). A hash is never sent to the
 * server; we move it into localStorage and strip it from the address bar.
 */
export default function Embed() {
  const [ready, setReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [agentId, setAgentId] = useState("shop-assistant");
  const [currentThreadId, setCurrentThreadId] = useState<string | null>(null);
  const [pageTitle, setPageTitle] = useState("");

  useEffect(() => {
    const h = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const t = h.get("t");
    if (t) {
      const c = tokenClaims(t);
      if (c?.sub !== undefined) setSession(t, { id: c.sub, name: h.get("n") || c.name || "" });
      window.history.replaceState(null, "", window.location.pathname);
    }
    // no token from the website -> anonymous visitor (server mints a throwaway identity)
    (async () => {
      setSignedIn(!!getToken() || (await guestLogin()));
      let id = localStorage.getItem(THREAD_KEY);  // one stable conversation id so the bot remembers earlier messages
      if (!id) { id = uuidv4(); localStorage.setItem(THREAD_KEY, id); }
      setCurrentThreadId(id);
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
    localStorage.setItem(THREAD_KEY, id);
    setCurrentThreadId(id);
  };
  const close = () => window.parent.postMessage({ type: "shopchat:close" }, "*");

  if (!ready) return null;

  return (
    <LayoutContext.Provider value={{ agentId, setAgentId, currentThreadId: currentThreadId as string, setCurrentThreadId: setCurrentThreadId as any }}>
     <div style={{ ["--bar" as any]: pageTitle ? "32px" : "0px" }}>
      <header className="h-[60px] bg-white border-b flex items-center gap-3 px-4" style={{ borderColor: "var(--line)" }}>
        <span className="w-8 h-8 rounded-lg flex items-center justify-center text-[16px] text-white shrink-0" style={{ background: "var(--lagoon)" }}><ShopOutlined /></span>
        <div className="leading-tight min-w-0">
          <div className="font-bold text-[15px] truncate">{SHOP_NAME}</div>
          <div className="text-[12px] truncate" style={{ color: "var(--slate)" }}>Trợ lý AI</div>
        </div>
        <div className="ml-auto flex items-center gap-1">
          {signedIn && <HandoffButton threadId={currentThreadId} />}
          {signedIn && (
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
      {signedIn ? (
        <ChatComponent key={currentThreadId} threadId={currentThreadId || ""} />
      ) : (
        <div className="p-6 text-center" style={{ color: "var(--slate)" }}>
          <p className="font-semibold" style={{ color: "var(--ink)" }}>Vui lòng đăng nhập trên website để trò chuyện.</p>
          <p className="mt-1 text-[13.5px]">Sau khi đăng nhập, mở lại khung chat này.</p>
        </div>
      )}
     </div>
    </LayoutContext.Provider>
  );
}
