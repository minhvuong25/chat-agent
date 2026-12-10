// Chat message type
export interface Message {
  id: string;
  type: "user" | "ai" | "tool";
  content: string;
  toolCall?: { calls: any[] };
  runId?: string; // server id of this answer, used for feedback
  cards?: { kind: "products" | "orders"; items: any[] }[]; // product / order cards shown under the reply
  suggest?: string[]; // follow-up question chips under the last answer
  sources?: { source: string; url?: string }[]; // where a knowledge answer came from (url = crawled web page)
}

// Chat component props
export interface ChatComponentProps {
  threadId: string;
}