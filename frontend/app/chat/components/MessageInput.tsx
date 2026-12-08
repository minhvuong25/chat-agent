import React from "react";
import { Button, Input } from "antd";
import { LoadingOutlined, SendOutlined } from "@ant-design/icons";

interface MessageInputProps {
  input: string;
  setInput: (value: string) => void;
  handleSend: () => void;
  isStreaming: boolean;
}

const MessageInput: React.FC<MessageInputProps> = ({ input, setInput, handleSend, isStreaming }) => {
  const canSend = input.trim().length > 0 && !isStreaming;

  return (
    <div className="px-4 pb-3 pt-2">
      <div className="max-w-[760px] mx-auto">
        <div className="flex items-end gap-2 bg-white border rounded-3xl pl-4 pr-2 py-2 shadow-sm"
             style={{ borderColor: "var(--line)" }}>
          <Input.TextArea
            value={input}
            variant="borderless"
            autoSize={{ minRows: 1, maxRows: 5 }}
            placeholder="Nhập câu hỏi của bạn…"
            aria-label="Nhập tin nhắn"
            disabled={isStreaming}
            onChange={(e) => setInput(e.target.value)}
            // Enter sends, Shift+Enter breaks the line. Ignore Enter while a Vietnamese IME is composing.
            onPressEnter={(e) => {
              if (e.shiftKey || e.nativeEvent.isComposing) return;
              e.preventDefault();
              if (canSend) handleSend();
            }}
            className="!px-0 !py-1.5 text-[15px]"
          />
          <Button type="primary" shape="circle" size="large" aria-label="Gửi tin nhắn"
                  icon={isStreaming ? <LoadingOutlined /> : <SendOutlined />}
                  onClick={handleSend} disabled={!canSend} />
        </div>
        <div className="text-center text-[11.5px] mt-2" style={{ color: "var(--slate)" }}>
          Trợ lý AI có thể nhầm lẫn. Với việc quan trọng, hãy kiểm tra lại hoặc gọi hotline của shop.
        </div>
      </div>
    </div>
  );
};

export default MessageInput;
