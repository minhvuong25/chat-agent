"use client";

import React, { useState } from "react";
import { Button, Input, Modal, message } from "antd";
import { CustomerServiceOutlined } from "@ant-design/icons";
import { authHeaders } from "../auth";

/** "Talk to a person": sends a hand-off request that staff see under Admin > Yêu cầu hỗ trợ. */
export default function HandoffButton({ threadId }: { threadId: string | null }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");

  const send = async () => {
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL}/chat/handoff`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ thread_id: threadId || "", note }),
      });
      if (res.status === 429) { message.warning("Bạn đã gửi nhiều yêu cầu. Vui lòng thử lại sau."); return; }
      if (!res.ok) throw new Error();
      message.success("Đã gửi yêu cầu. Nhân viên của shop sẽ liên hệ lại với bạn.");
      setOpen(false); setNote("");
    } catch { message.error("Chưa gửi được yêu cầu, vui lòng thử lại."); }
  };

  return (
    <>
      <Button icon={<CustomerServiceOutlined />} aria-label="Gặp nhân viên" title="Gặp nhân viên" onClick={() => setOpen(true)}>
        <span className="hidden sm:inline">Gặp nhân viên</span>
      </Button>
      <Modal open={open} title="Gặp nhân viên" okText="Gửi yêu cầu" cancelText="Hủy" centered onOk={send} onCancel={() => setOpen(false)}>
        <p className="mb-2 text-[13.5px]" style={{ color: "var(--slate)" }}>Bạn cần nhân viên hỗ trợ việc gì? Shop sẽ liên hệ lại với bạn.</p>
        <Input.TextArea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ví dụ: Mình muốn đổi size cho đơn DH2002" />
      </Modal>
    </>
  );
}
