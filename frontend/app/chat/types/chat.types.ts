// Chat message type
export interface Message {
  id: string;
  type: "user" | "ai" | "tool";
  content: string;
  toolCall?: { calls: any[] };
  runId?: string; // server id of this answer, used for feedback
  cards?: { kind: "products" | "orders"; items: any[] }[]; // product / order cards shown under the reply
}

// Chat component props
export interface ChatComponentProps {
  threadId: string;
}