import React, { useState, useRef, useEffect } from "react";
import { v4 as uuidv4 } from "uuid";
import MessageInput from "../components/MessageInput";
import { useLayoutContext } from '../../layout-context';
import { Message, ChatComponentProps } from '../types/chat.types';
import { useStreamChat } from '../hooks/useStreamChat';
import MessageBubble from '../components/MessageBubble';
import useChatActions from '../hooks/useChatActions';
import { CarOutlined, CustomerServiceOutlined, FileSearchOutlined, LinkOutlined, MailOutlined, PhoneOutlined, QuestionCircleOutlined, ReadOutlined, SafetyCertificateOutlined, SearchOutlined } from '@ant-design/icons';
import { getUser } from '../../auth';
import { getPage, onPage } from '../../pageContext';
import { getBrand } from '../../brand';

const ChatComponent: React.FC<ChatComponentProps> = ({
  threadId,
}) => {
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const messagesEndRef = useRef(null);
  const { agentId, setAgentId, currentThreadId, setCurrentThreadId } = useLayoutContext()

  useEffect(() => {
    if(threadId){
      setCurrentThreadId(threadId)
    }
  });
  
  
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => scrollToBottom(), [messages]);

  useEffect(() => {
    if(messages.length > 0){
      localStorage.setItem(
        "chatMessages-" + currentThreadId,
        JSON.stringify(messages)
      );
    } 
  }, [messages]);


  const { handleNewChat } = useChatActions({ setMessages, setInput, isStreaming, setIsStreaming });

  useEffect(() => {
    console.log("currentThreadId", currentThreadId);
    if(!currentThreadId || currentThreadId === "") {
      handleNewChat();
      return;
    }
    const storedMessages = localStorage.getItem(
      "chatMessages-" + currentThreadId
    );
    if (storedMessages) {
      setMessages(JSON.parse(storedMessages));
    } else {
      setMessages([]);
    }
  }, [currentThreadId]);

  const { handleStream } = useStreamChat({ currentThreadId, agentId, setMessages, isStreaming, setIsStreaming });

  const handleSend = async (text?: string) => {
    const msg = (text ?? input).trim();
    if (!msg || isStreaming) return;
    setInput("");

    setIsStreaming(true);
    if (!currentThreadId) {
      setCurrentThreadId(uuidv4());
      window.dispatchEvent(
        new CustomEvent("add-session", {
          detail: { threadId: currentThreadId, msg },
        })
      );
    }
    await handleStream(msg);
  };

  const [pageTitle, setPageTitle] = useState("");
  useEffect(() => { setPageTitle(getPage().title); return onPage(() => setPageTitle(getPage().title)); }, []);

  // the shop's own starter questions replace the generic shop cards (set in admin > Giao diện)
  const own = getBrand().suggestions.map((t) => ({ icon: <QuestionCircleOutlined />, title: t, hint: "", text: t }));
  const quick = [
    ...(pageTitle ? [{ icon: <ReadOutlined />, title: "Tóm tắt trang này", hint: "Ý chính của trang bạn đang xem", text: "Tóm tắt giúp tôi trang tôi đang xem." }] : []),
    ...(own.length ? own : [
      { icon: <SearchOutlined />, title: "Tìm sản phẩm", hint: "Xem shop đang bán gì", text: "Shop đang bán những sản phẩm nào?" },
      { icon: <FileSearchOutlined />, title: "Tra đơn hàng", hint: "Đơn của bạn đang ở đâu", text: "Đơn hàng của tôi đang ở đâu?" },
      { icon: <SafetyCertificateOutlined />, title: "Đổi trả và bảo hành", hint: "Điều kiện và thời hạn", text: "Chính sách đổi trả và bảo hành như thế nào?" },
      { icon: <CarOutlined />, title: "Giao hàng", hint: "Phí ship và thời gian nhận", text: "Phí ship và thời gian giao hàng thế nào?" },
    ]),
  ];
  const contactIcon = (url: string) => url.startsWith("tel:") ? <PhoneOutlined /> : url.startsWith("mailto:") ? <MailOutlined /> : <LinkOutlined />;
  const firstName = (getUser()?.name || "").split(" ").slice(-1)[0];

  return (
    <div className="flex flex-col" style={{ height: "calc(100vh - 60px - var(--bar, 0px))" }}>
      <div className="chat-messages flex-1 overflow-y-auto px-4 pt-6 pb-2">
        <div className="max-w-[760px] mx-auto">
          {messages.length === 0 && (
            <div className="pt-6 md:pt-14">
              <div className="inline-flex items-center gap-2 text-[12.5px] font-medium px-3 py-1 rounded-full"
                   style={{ background: "var(--lagoon-soft)", color: "var(--lagoon)" }}>
                <CustomerServiceOutlined /> Trợ lý AI của {getBrand().name}
              </div>
              <h1 className="mt-4 text-[28px] md:text-[34px] font-bold leading-tight tracking-tight" style={{ letterSpacing: "-0.02em" }}>
                {getBrand().greeting ? getBrand().greeting : (<>
                  {firstName ? `Chào ${firstName},` : "Xin chào,"}<br />
                  <span style={{ color: "var(--slate)", fontWeight: 600 }}>bạn cần tìm gì hôm nay?</span>
                </>)}
              </h1>
              <div className="mt-7 grid grid-cols-1 sm:grid-cols-2 gap-3">
                {quick.map((q) => (
                  <button key={q.title} type="button" onClick={() => handleSend(q.text)} disabled={isStreaming}
                          className="text-left bg-white border rounded-2xl px-4 py-3.5 flex items-center gap-3 transition-colors hover:border-[color:var(--lagoon)] focus-visible:outline focus-visible:outline-2"
                          style={{ borderColor: "var(--line)" }}>
                    <span className="w-9 h-9 rounded-xl flex items-center justify-center text-[17px] shrink-0"
                          style={{ background: "var(--lagoon-soft)", color: "var(--lagoon)" }}>{q.icon}</span>
                    <span>
                      <span className="block text-[14.5px] font-semibold">{q.title}</span>
                      {q.hint && <span className="block text-[12.5px]" style={{ color: "var(--slate)" }}>{q.hint}</span>}
                    </span>
                  </button>
                ))}
              </div>
              {getBrand().contacts.length > 0 && (
                <div className="mt-6">
                  <div className="text-[13px] font-semibold mb-2" style={{ color: "var(--lagoon)" }}>Liên hệ nhanh</div>
                  <div className="flex flex-col gap-2">
                    {getBrand().contacts.map((c) => {
                      const row = (
                        <>
                          <span className="flex items-center gap-2 min-w-0" style={{ color: "var(--lagoon)" }}>{contactIcon(c.url)}<span className="truncate font-medium" style={{ color: "var(--ink)" }}>{c.label}</span></span>
                          <span className="font-bold shrink-0 mono" style={{ color: "var(--lagoon)" }}>{c.value}</span>
                        </>
                      );
                      const cls = "bg-white border rounded-xl px-4 py-3 flex items-center justify-between gap-3 text-[14px]";
                      return c.url ? (
                        <a key={c.label} href={c.url} target="_blank" rel="noopener noreferrer" className={cls + " hover:border-[color:var(--lagoon)]"} style={{ borderColor: "var(--line)" }}>{row}</a>
                      ) : (
                        <div key={c.label} className={cls} style={{ borderColor: "var(--line)" }}>{row}</div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
          {messages.map((msg) => (
            <MessageBubble key={msg.id} message={msg} isStreaming={isStreaming} />
          ))}
          {!isStreaming && messages[messages.length - 1]?.suggest?.length ? (
            <div className="flex flex-wrap gap-2 mt-1 mb-2" aria-label="Câu hỏi gợi ý">
              {messages[messages.length - 1].suggest!.map((q) => (
                <button key={q} type="button" onClick={() => handleSend(q)}
                        className="text-[13px] px-3 py-1.5 rounded-full border bg-white hover:border-[color:var(--lagoon)]"
                        style={{ borderColor: "var(--line)", color: "var(--lagoon)" }}>{q}</button>
              ))}
            </div>
          ) : null}
          <div ref={messagesEndRef} />
        </div>
      </div>
      <MessageInput
        input={input}
        setInput={setInput}
        handleSend={() => handleSend()}
        isStreaming={isStreaming}
      />
    </div>
  );
};

export default ChatComponent;
