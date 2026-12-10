import { authHeaders, clearAuth } from "../../auth";
import { getPage } from "../../pageContext";
import { message } from "antd";
import { Message } from "../types/chat.types";

interface UseStreamChatProps {
  currentThreadId: string;
  agentId: string;
  setMessages: React.Dispatch<React.SetStateAction<Message[]>>;
  isStreaming: boolean;
  setIsStreaming: (value: boolean) => void;
}


export const useStreamChat = ({
  currentThreadId,
  agentId,
  setMessages,
  isStreaming,
  setIsStreaming,
}: UseStreamChatProps) => {
  const handleStream = async (input: string) => {
    if (!input.trim() || isStreaming) return;
    setIsStreaming(true);

    const newUserMessage: Message = {
      id: `user_${Date.now()}`,
      type: "user",
      content: input,
    };
    const newAiMessage: Message = {
      id: `ai_${Date.now()}`,
      type: "ai",
      content: "",
    };
    setMessages((prev: Message[]) => [...prev, newUserMessage, newAiMessage]);

    try {
      const requestMsg = {
        thread_id: currentThreadId,
        role: "user",
        message: input,
        agent_id: agentId,
        page_title: getPage().title || undefined,
        page_url: getPage().url || undefined,
        page_text: getPage().text || undefined,
      };

      const response = await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify(requestMsg),
      });
      if (response.status === 401) {
        clearAuth();
        window.location.reload();
        return;
      }
      if (response.status === 429) {
        // rate limited: show the server's message in the bubble instead of an empty reply
        const info = await response.json().catch(() => ({}));
        setMessages((prev: Message[]) =>
          prev.map((m, i) => (i === prev.length - 1 ? { ...m, content: info.detail || "Bạn gửi quá nhiều yêu cầu. Vui lòng thử lại sau ít phút." } : m)));
        setIsStreaming(false);
        return;
      }
      const reader = response.body?.getReader();
      const decoder = new TextDecoder();

      let buffer = "";
      while (reader) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        // keep the last (possibly incomplete) line for the next chunk
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        lines.forEach((line) => {
          if (line.startsWith("data: ")) {
            const data = JSON.parse(line.slice(6));
            switch (data.type) {
              case "message":
                handleMessageData(data.content);
                break;
              case "token":
                handleTokenData(data.content);
                break;
              case "error":
                setMessages((prev: Message[]) =>
                  prev.map((m, i) => (i === prev.length - 1 && !m.content ? { ...m, content: String(data.content) } : m)));
                break;
              case "cards":
                setMessages((prev: Message[]) =>
                  prev.map((m, i) => {
                    if (i !== prev.length - 1) return m;
                    // several searches in one answer -> one row; skip items already shown
                    const groups = [...(m.cards || [])];
                    const key = (x: any) => x.sku ?? x.code;
                    const last = groups[groups.length - 1];
                    if (last && last.kind === data.kind) {
                      const seen = new Set(last.items.map(key));
                      groups[groups.length - 1] = { ...last, items: [...last.items, ...data.items.filter((x: any) => !seen.has(key(x)))] };
                    } else {
                      groups.push({ kind: data.kind, items: data.items });
                    }
                    return { ...m, cards: groups };
                  }));
                break;
              case "suggest":
                setMessages((prev: Message[]) => prev.map((m, i) => (i === prev.length - 1 ? { ...m, suggest: data.items } : m)));
                break;
              case "sources":
                setMessages((prev: Message[]) =>
                  prev.map((m, i) => {
                    if (i !== prev.length - 1) return m;
                    const have = m.sources || [];
                    const fresh = (data.items as { source: string; url?: string }[]).filter((x) => !have.some((h) => h.source === x.source && h.url === x.url));
                    return { ...m, sources: [...have, ...fresh].slice(0, 3) };
                  }));
                break;
              case "end":
                setIsStreaming(false);
                reader.cancel();
                break;
            }
          }
        });
      }
    } catch (error) {
      console.error(" Request Failed:", error);
      message.error(" Request Failed, Please try again later.");
      setIsStreaming(false);
    }
  };

  const handleMessageData = (content: any) => {
    if (content.type === "ai" && content.tool_calls.length > 0) {
      setMessages((prev) =>{
        var addCalls = []
        const calls = prev[prev.length - 1].toolCall?.calls || []
        const toolCalls = content.tool_calls;
        if(calls.length === 0){
          addCalls = toolCalls;
        }else{
          calls.map((call) => {
            for (const toolCall of toolCalls) {
              if (call.id != toolCall.id) {
                if(addCalls.find((c) => c.id === toolCall.id) == null){
                  addCalls.push(toolCall);
                }
              }
            }
          });
        }
        return prev.map((msg, i) =>
          i === prev.length - 1
            ? {
                ...msg,
                toolCall: { ...msg.toolCall, calls: [...(msg?.toolCall?.calls || []), ...addCalls] },
              }
            : msg
        )
      }
      );
    }else if (content.type === "ai" && content.content) {
      setMessages((prev) =>
        prev.map((msg, i) =>
          i === prev.length - 1 ? { ...msg, content: content.content, runId: content.run_id } : msg
        )
      );
    }
    if (content.type === "tool") {
      setMessages((prev) => {
        const updatedCalls = prev[prev.length - 1].toolCall.calls.map((call) =>
          call.id === content.tool_call_id
            ? { ...call, result: content.content }
            : call
        );
        return prev.map((msg, i) =>
          i === prev.length - 1
            ? {
                ...msg,
                toolCall: { ...msg.toolCall, calls: [...updatedCalls] },
              }
            : msg
        );
      });
    }
  };

  const handleTokenData = (token: string) => {
    setMessages((prev) =>
      prev.map((msg, i) =>
        i === prev.length - 1 ? { ...msg, content: msg.content + token } : msg
      )
    );
  };


  return { handleStream };
};
