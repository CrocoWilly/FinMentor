// Consumes the backend's SSE chat stream.
//
// We use fetch + ReadableStream, not the browser's native EventSource, because EventSource
// is GET-only and cannot send a request body or custom headers — and we POST the message
// (and will later add an Authorization header). See ADR-0001. This means we parse the SSE
// wire format (frames separated by a blank line, each with `event:` and `data:` lines)
// ourselves.

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type ChatEvent =
  | { event: "start"; data: Record<string, unknown> }
  | { event: "token"; data: { content: string } }
  | { event: "metadata"; data: ChatMetadata }
  | { event: "done"; data: { status: string } }
  | { event: "error"; data: { code: string; message: string } };

export interface ChatMetadata {
  provider: string;
  model: string | null;
  time_to_first_token_ms: number;
  total_latency_ms: number;
  tokens_generated: number;
  tokens_per_second: number;
}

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

export async function* streamChat(
  content: string,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
    signal,
  });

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
    // A frame ends at a blank line. The last piece may be incomplete, so hold it back
    // in the buffer until the next chunk completes it.
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (!frame.trim()) continue;
      const parsed = parseFrame(frame);
      if (parsed) yield parsed;
    }
  }
}
