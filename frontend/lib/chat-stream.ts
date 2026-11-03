// Streams a persisted chat turn from POST /api/conversations/{id}/messages.
// fetch + ReadableStream (not EventSource) so we can POST, send the Authorization header,
// and a client_message_id body (ADR-0001). Frame parsing is unchanged from Epic 1.
import { createClient } from "@/lib/supabase/client";
import type { ChatMetadata, Citation, RetrievalStatus } from "@/lib/schemas";

// Re-exported so existing importers keep working now that the declaration lives in schemas.
// A bare `export type { X } from` would not bring X into this module's own scope, and the
// ChatEvent union below needs it.
export type { ChatMetadata };

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

/** The server recognised this client_message_id as one it has already accepted (409). */
export class DuplicateMessageError extends Error {
  constructor() {
    super("This message was already submitted.");
    this.name = "DuplicateMessageError";
  }
}

export type ChatEvent =
  | {
      event: "start";
      data: {
        user_message_id: string;
        assistant_message_id: string;
        retrieval_status: RetrievalStatus;
      };
    }
  | { event: "citation"; data: Citation }
  | { event: "token"; data: { content: string } }
  | { event: "metadata"; data: ChatMetadata }
  | { event: "done"; data: { assistant_message_id: string; status: string } }
  | { event: "error"; data: { code: string; message: string } };

function parseFrame(frame: string): ChatEvent | null {
  let event = "";
  let data = "";
  for (const line of frame.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7);
    else if (line.startsWith("data: ")) data = line.slice(6);
  }
  if (!event) return null;
  return { event, data: JSON.parse(data) } as ChatEvent;
}

export async function* streamMessage(
  conversationId: string,
  content: string,
  clientMessageId: string,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const {
    data: { session },
  } = await createClient().auth.getSession();

  const response = await fetch(`${API_BASE}/api/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(session?.access_token ? { Authorization: `Bearer ${session.access_token}` } : {}),
    },
    body: JSON.stringify({ content, client_message_id: clientMessageId }),
    signal,
  });

  if (response.status === 409) {
    // The backend already has this client_message_id — the turn exists; reload history
    // rather than generating it again.
    throw new DuplicateMessageError();
  }
  if (!response.ok || !response.body) {
    throw new Error(`Stream request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (!frame.trim()) continue;
      const parsed = parseFrame(frame);
      if (parsed) yield parsed;
    }
  }
}
