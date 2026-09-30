"use client";

// Conversation-bound chat: a sidebar lists the user's conversations; the main pane shows
// the selected conversation's history (loaded from the backend) and streams new turns into
// it. Streaming logic is bound to a conversation id and attaches a client_message_id.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { useConversations } from "@/hooks/use-conversations";
import { useMessages } from "@/hooks/use-messages";
import { type ChatMetadata, DuplicateMessageError, streamMessage } from "@/lib/chat-stream";
import type { MessageDTO } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/client";

interface UIMessage {
  role: "user" | "assistant";
  content: string;
  metadata?: ChatMetadata;
}

/** A turn the user can submit again. Carries the original client_message_id so the retry
 *  is the same turn to the backend, not a second one. */
interface PendingRetry {
  content: string;
  clientMessageId: string;
}

/** Outcome shown after a turn fails. `retry` is set only when resending is the right
 *  move — a dropped connection, where the server may never have seen the turn. */
interface Failure {
  message: string;
  retry: PendingRetry | null;
}

function uuid(): string {
  return crypto.randomUUID();
}

export function Chat() {
  const queryClient = useQueryClient();
  const { conversations, createConversation, deleteConversation } = useConversations();
  const [activeId, setActiveId] = useState<string | null>(null);
  const { data: history } = useMessages(activeId);

  const [live, setLive] = useState<UIMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  // Kept outside `live` so it survives the overlay being cleared when the turn ends.
  const [failure, setFailure] = useState<Failure | null>(null);
  const retry = failure?.retry ?? null;
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Show persisted history for the active conversation; live overlays it while streaming.
  const messages: UIMessage[] = live.length
    ? live
    : (history?.items ?? []).map((m: MessageDTO) => ({
        role: m.role === "user" ? "user" : "assistant",
        content: m.content,
        // Carry the persisted metrics so the tok/s line still shows after streaming ends
        // and the view switches from the live overlay to the loaded history.
        metadata:
          m.tokens_per_second != null
            ? {
                provider: m.model_provider ?? "",
                model: null,
                time_to_first_token_ms: m.time_to_first_token_ms ?? 0,
                total_latency_ms: 0,
                tokens_generated: 0,
                tokens_per_second: Number(m.tokens_per_second),
              }
            : undefined,
      }));

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages]);

  // Switching conversations clears the live overlay so the freshly-loaded history shows.
  const select = (id: string | null) => {
    setActiveId(id);
    setLive([]);
    setFailure(null);
  };

  const newConversation = async () => {
    const conv = await createConversation();
    select(conv.id);
  };

  // `resend` replays a failed turn. The client_message_id identifies the user's intent,
  // not the HTTP attempt, so a retry reuses it: the backend then recognises the turn it
  // already stored (409) instead of creating a duplicate.
  const send = async (resend?: PendingRetry) => {
    const content = resend?.content ?? input.trim();
    if (!content || isStreaming || !activeId) return;
    const clientMessageId = resend?.clientMessageId ?? uuid();
    if (!resend) setInput("");
    setFailure(null);
    setIsStreaming(true);

    const base: UIMessage[] = [
      ...messages,
      { role: "user", content },
      { role: "assistant", content: "" },
    ];
    setLive(base);
    const patchLast = (patch: (m: UIMessage) => UIMessage) =>
      setLive((prev) => {
        const next = [...prev];
        next[next.length - 1] = patch(next[next.length - 1]);
        return next;
      });

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      for await (const ev of streamMessage(
        activeId,
        content,
        clientMessageId,
        controller.signal,
      )) {
        if (ev.event === "token") {
          patchLast((m) => ({ ...m, content: m.content + ev.data.content }));
        } else if (ev.event === "metadata") {
          patchLast((m) => ({ ...m, metadata: ev.data }));
        } else if (ev.event === "error") {
          // The turn reached the backend and was finalised as failed, so resending this
          // id would only collide — the user asks again instead.
          setFailure({ message: ev.data.message, retry: null });
        }
      }
    } catch (err) {
      if (err instanceof DuplicateMessageError) {
        setFailure({ message: "這則訊息先前已送出，已為你載入既有的回答。", retry: null });
      } else if (!(err instanceof DOMException && err.name === "AbortError")) {
        // The server may never have seen this turn — resending the same id is safe.
        setFailure({
          message: "連線中斷。",
          retry: { content, clientMessageId },
        });
      }
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
      // Persisted history is now authoritative; refresh it and the sidebar (auto-title).
      await queryClient.invalidateQueries({ queryKey: ["messages", activeId] });
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      setLive([]);
    }
  };

  const signOut = async () => {
    await createClient().auth.signOut();
    window.location.href = "/login";
  };

  return (
    <div className="mx-auto flex h-dvh w-full max-w-5xl">
      {/* Sidebar */}
      <aside className="flex w-64 flex-col border-r border-black/10 dark:border-white/10">
        <button
          onClick={newConversation}
          className="m-3 rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white"
        >
          + 新對話
        </button>
        <div className="flex-1 overflow-y-auto px-2">
          {conversations.map((c) => (
            <div key={c.id} className="group flex items-center">
              <button
                onClick={() => select(c.id)}
                className={`flex-1 truncate rounded px-2 py-2 text-left text-sm ${
                  c.id === activeId
                    ? "bg-black/10 dark:bg-white/15"
                    : "hover:bg-black/5 dark:hover:bg-white/10"
                }`}
              >
                {c.title}
              </button>
              <button
                onClick={async () => {
                  await deleteConversation(c.id);
                  if (activeId === c.id) select(null);
                }}
                className="px-2 text-black/30 opacity-0 group-hover:opacity-100 dark:text-white/30"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
        <button
          onClick={signOut}
          className="m-3 text-left text-sm text-black/50 dark:text-white/50"
        >
          登出
        </button>
      </aside>

      {/* Main pane */}
      <main className="flex flex-1 flex-col">
        <header className="border-b border-black/10 px-4 py-3 dark:border-white/10">
          <h1 className="text-lg font-semibold">FinMentor</h1>
          <p className="text-xs text-black/50 dark:text-white/50">個人 AI 財經導師</p>
        </header>

        <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-6">
          {!activeId && (
            <p className="mt-20 text-center text-sm text-black/40 dark:text-white/40">
              選擇左側對話，或按「+ 新對話」開始。
            </p>
          )}
          {messages.map((message, i) => (
            <div
              key={i}
              className={message.role === "user" ? "flex justify-end" : "flex justify-start"}
            >
              <div
                className={
                  message.role === "user"
                    ? "max-w-[85%] rounded-2xl bg-blue-600 px-4 py-2 text-white"
                    : "max-w-[85%] rounded-2xl bg-black/5 px-4 py-2 dark:bg-white/10"
                }
              >
                <p className="whitespace-pre-wrap break-words">
                  {message.content}
                  {message.role === "assistant" &&
                    isStreaming &&
                    i === messages.length - 1 &&
                    !failure && <span className="animate-pulse">▋</span>}
                </p>
                {message.metadata && (
                  <p className="mt-1 text-[11px] text-black/40 dark:text-white/40">
                    {message.metadata.tokens_per_second} tok/s · 首字{" "}
                    {message.metadata.time_to_first_token_ms}ms · {message.metadata.provider}
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>

        {failure && (
          <div className="mx-4 mb-2 flex items-center gap-3 rounded-lg bg-red-500/10 px-3 py-2 text-sm text-red-600 dark:text-red-400">
            <span className="flex-1">{failure.message}</span>
            {retry && (
              <button
                type="button"
                onClick={() => send(retry)}
                className="shrink-0 rounded-full bg-red-600 px-3 py-1 text-xs font-medium text-white"
              >
                重試
              </button>
            )}
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
          className="border-t border-black/10 p-4 dark:border-white/10"
        >
          <p className="pb-2 text-center text-[11px] text-black/40 dark:text-white/40">
            FinMentor 提供的是理財觀念教學，非投資建議。
          </p>
          <div className="flex gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={!activeId}
              placeholder={activeId ? "輸入你的問題…" : "先選擇或建立一個對話"}
              className="flex-1 rounded-full border border-black/15 bg-transparent px-4 py-2 outline-none focus:border-blue-500 disabled:opacity-50 dark:border-white/20"
            />
            {isStreaming ? (
              <button
                type="button"
                onClick={() => abortRef.current?.abort()}
                className="rounded-full bg-black/10 px-5 py-2 font-medium dark:bg-white/15"
              >
                停止
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim() || !activeId}
                className="rounded-full bg-blue-600 px-5 py-2 font-medium text-white disabled:opacity-40"
              >
                送出
              </button>
            )}
          </div>
        </form>
      </main>
    </div>
  );
}
