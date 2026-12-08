"use client";

import React from "react";

import { ConfigProvider, Layout, Button, Modal, Input, Tooltip, message } from "antd";
import { useState, useEffect, useRef } from "react";
import { BarsOutlined, LogoutOutlined, ShopOutlined } from "@ant-design/icons";
import HandoffButton from "./components/HandoffButton";
import "./globals.css";
import { v4 as uuidv4 } from "uuid";
import { usePathname } from "next/navigation";
import { LayoutContext } from "./layout-context";
import SessionListItem from './components/SessionListItem';
import SiderComponent from './components/SiderComponent';
import { AuthUser, clearAuth, devLogin, getUser } from "./auth";
import { FONT_LINKS, SHOP_NAME, theme } from "./theme";

const { Header, Content } = Layout;

  // Since ReactNode may not be imported correctly, use the more generic type 'any' instead
export default function RootLayout({ children }: { children: any }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [employeeNo, setEmployeeNo] = useState("");
  useEffect(() => { setUser(getUser()); setAuthReady(true); }, []);
  const doLogin = async () => {
    try { setUser(await devLogin(employeeNo.trim())); }
    catch (e: any) { message.error(e.message); }
  };
  const logout = () => { clearAuth(); window.location.href = "/"; };
  const [sessions, setSessions] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("chatSessions") || "[]");
    } catch (e) {
      return [];
    }
  });


  const [currentThreadId, setCurrentThreadId] = useState(null);

  const [agentId, setAgentId] = useState("shop-assistant");


  //listen new-chat event
  useEffect(() => {
    const addSession = (event: CustomEvent) => {
      const { threadId, msg } = event.detail;
      handleAddSession(threadId, msg);
    };
    window.addEventListener("add-session", addSession);
    return () => {
      window.removeEventListener("add-session", addSession);
    };
  }, []);

  const handleAddSession = (newThreadId: string, startMsg: string) => {
    if (!newThreadId) {
      newThreadId = uuidv4();
    }
    if (!startMsg) {
      startMsg = "Cuộc trò chuyện mới";
    }
    const newSession = {
      threadId: newThreadId,
      name: startMsg.substring(0, 28),
      lastUpdated: Date.now(),
    };
    // left sider auto select new session
    setSessions((prev) => [...prev, newSession]);
    setCurrentThreadId(newThreadId);
    localStorage.setItem(
      "chatSessions",
      JSON.stringify([...sessions, newSession])
    );
    window.history.pushState({}, "", `/chat/${newThreadId}`);
  };

  // delete session
  const handleDeleteSession = (delThreadId: string) => {
    const newSessions = sessions.filter(
      (session) => session.threadId !== delThreadId
    );
    setSessions(newSessions);
    localStorage.setItem("chatSessions", JSON.stringify(newSessions));
    localStorage.removeItem( "chatMessages-" + delThreadId);
    if(newSessions.length > 0){
      setCurrentThreadId([...newSessions].reverse()[0]?.threadId || "");
      window.history.pushState({}, "", `/chat/${currentThreadId}`);
    }else{
      setCurrentThreadId(null);
      window.history.pushState({}, "", "/chat");
    }
  };

  const handlerNewChat = () => {
    setCurrentThreadId(null);
    window.history.pushState({}, "", "/chat");
  };

  const selectAgent = (value: string) => {
    console.log("selectAgent", value);
    setAgentId(value);
    handlerNewChat();
  };

  const [items, setItems] = useState([]);
  useEffect(() => {
    const reversedSessions = [...sessions].reverse();
    setItems(() => {
      return reversedSessions.map((session) => ({
        key: session.threadId,
        label: <SessionListItem session={session} onDelete={handleDeleteSession} />,
      }));
    });
  }, [sessions]);

  // admin pages have their own screens: no customer sidebar and no customer login box
  if (pathname?.startsWith("/admin") || pathname?.startsWith("/embed")) {
    return (
      <html lang="vi">
        <head><link rel="stylesheet" href={FONT_LINKS} /></head>
        <body className="min-h-screen"><ConfigProvider theme={theme}>{children}</ConfigProvider></body>
      </html>
    );
  }

  return (
    <LayoutContext.Provider value={{ agentId, setAgentId, currentThreadId, setCurrentThreadId }}>
      <html lang="vi">
        <head><link rel="stylesheet" href={FONT_LINKS} /></head>
        <body className="min-h-screen">
          <ConfigProvider theme={theme}>
            <Layout style={{ minHeight: "100vh" }}>
              <SiderComponent
                collapsed={collapsed}
                onCollapse={setCollapsed}
                sessions={sessions}
                handleDeleteSession={handleDeleteSession}
                handlerNewChat={handlerNewChat}
                items={items}
                onSelectSession={(key) => {
                  setCurrentThreadId(key);
                  const newPath = `/chat/${key}`;
                  window.history.pushState({}, "", newPath);
                }}
              />
              <Layout style={{ background: "var(--mist)" }}>
                <Header className="flex items-center gap-3 border-b" style={{ borderColor: "var(--line)" }}>
                  <Button type="text" aria-label="Mở danh sách cuộc trò chuyện" icon={<BarsOutlined />}
                          onClick={() => setCollapsed(!collapsed)} />
                  <span className="w-8 h-8 rounded-lg flex items-center justify-center text-[16px] text-white shrink-0"
                        style={{ background: "var(--lagoon)" }}><ShopOutlined /></span>
                  <div className="leading-tight min-w-0">
                    <div className="font-bold text-[15px] truncate">{SHOP_NAME}</div>
                    <div className="text-[12px] truncate" style={{ color: "var(--slate)" }}>Trợ lý AI · trả lời trong vài giây</div>
                  </div>
                  {user && (
                    <div className="flex items-center ml-auto gap-2">
                      <HandoffButton threadId={currentThreadId} />
                      <span className="hidden sm:inline text-[13.5px]" style={{ color: "var(--slate)" }}>{user.name}</span>
                      <Tooltip title="Đăng xuất">
                        <Button type="text" aria-label="Đăng xuất" icon={<LogoutOutlined />} onClick={logout} />
                      </Tooltip>
                    </div>
                  )}
                </Header>
                <Content>{user ? children : null}</Content>
              </Layout>
            </Layout>
            <Modal open={authReady && !user} closable={false} maskClosable={false} footer={null} centered width={380}>
              <div className="text-center pt-2">
                <span className="w-12 h-12 rounded-2xl inline-flex items-center justify-center text-[22px] text-white"
                      style={{ background: "var(--lagoon)" }}><ShopOutlined /></span>
                <h2 className="mt-3 text-[20px] font-bold">Chào mừng đến {SHOP_NAME}</h2>
                <p className="mt-1 text-[13.5px]" style={{ color: "var(--slate)" }}>
                  Đăng nhập để trợ lý tra đơn hàng và tư vấn cho riêng bạn.
                </p>
              </div>
              <label htmlFor="customer-code" className="block mt-5 mb-1.5 text-[13px] font-medium">Mã khách hàng</label>
              <Input id="customer-code" size="large" value={employeeNo} placeholder="Ví dụ: KH001" autoFocus
                     onChange={(e) => setEmployeeNo(e.target.value)} onPressEnter={doLogin} />
              <Button type="primary" size="large" block className="mt-4" onClick={doLogin}>Đăng nhập</Button>
              <p className="mt-3 text-center text-[12px]" style={{ color: "var(--slate)" }}>Bản demo: dùng KH001, KH002 hoặc KH003.</p>
            </Modal>
          </ConfigProvider>
        </body>
      </html>
    </LayoutContext.Provider>
  );
}
