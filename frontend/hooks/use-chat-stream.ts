// Chat state + streaming orchestration for the UI.
//
// Holds the message list, drives streamChat(), and appends tokens to the in-progress
// assistant message as they arrive — which is what produces the typewriter effect (React
// re-renders on each state update). Foundation scope: state is in-memory only; persistence
// and conversation ownership arrive in Epic 3.

import { useCallback, useRef, useState } from "react";

import { type ChatMetadata, streamChat } from "@/lib/chat-stream";

export interface Message {
  role: "user" | "assistant";
  content: string;
  metadata?: ChatMetadata;
  error?: string;
}

export function useChatStream() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const send = useCallback(async (content: string) => {
    const controller = new AbortController();
    abortRef.current = controller;
    setIsStreaming(true);

    // Append the user's message and an empty assistant message to fill in as tokens stream.
    setMessages((prev) => [
      ...prev,
      { role: "user", content },
      { role: "assistant", content: "" },
    ]);

    // Mutate only the last message (the assistant placeholder) on each event.
    const updateAssistant = (patch: (m: Message) => Message) =>
      setMessages((prev) => {
        const next = [...prev];
        next[next.length - 1] = patch(next[next.length - 1]);
        return next;
      });

    try {
      for await (const ev of streamChat(content, controller.signal)) {
        if (ev.event === "token") {
          updateAssistant((m) => ({ ...m, content: m.content + ev.data.content }));
        } else if (ev.event === "metadata") {
          updateAssistant((m) => ({ ...m, metadata: ev.data }));
        } else if (ev.event === "error") {
          updateAssistant((m) => ({ ...m, error: ev.data.message }));
        }
      }
    } catch (err) {
      // AbortError is expected on cancel; anything else is a real failure.
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        updateAssistant((m) => ({ ...m, error: "連線中斷，請重試。" }));
      }
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
    }
  }, []);

  const cancel = useCallback(() => abortRef.current?.abort(), []);

  return { messages, isStreaming, send, cancel };
}
