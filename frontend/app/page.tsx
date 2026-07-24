"use client";

// Foundation chat UI: send a question, watch the answer stream in token by token.
// "use client" because this component holds state and streams over fetch — it must run in
// the browser, not be server-rendered.

import { useEffect, useRef, useState } from "react";

import { useChatStream } from "@/hooks/use-chat-stream";

export default function ChatPage() {
  const { messages, isStreaming, send, cancel } = useChatStream();
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  // Keep the newest message in view as tokens stream in.
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isStreaming) return;
    send(trimmed);
    setInput("");
  };

  return (
    <main className="mx-auto flex h-dvh w-full max-w-2xl flex-col">
      <header className="border-b border-black/10 px-4 py-3 dark:border-white/10">
        <h1 className="text-lg font-semibold">FinMentor</h1>
        <p className="text-xs text-black/50 dark:text-white/50">個人 AI 財經導師</p>
      </header>

      <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-6">
        {messages.length === 0 && (
          <p className="mt-20 text-center text-sm text-black/40 dark:text-white/40">
            試著問：「什麼是 ETF？」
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
                {/* Blinking caret while this assistant message is still streaming. */}
                {message.role === "assistant" &&
                  isStreaming &&
                  i === messages.length - 1 &&
                  !message.error && <span className="animate-pulse">▋</span>}
              </p>

              {message.error && <p className="mt-1 text-sm text-red-500">{message.error}</p>}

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

      <form onSubmit={handleSubmit} className="border-t border-black/10 p-4 dark:border-white/10">
        <div className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="輸入你的問題…"
            className="flex-1 rounded-full border border-black/15 bg-transparent px-4 py-2 outline-none focus:border-blue-500 dark:border-white/20"
          />
          {isStreaming ? (
            <button
              type="button"
              onClick={cancel}
              className="rounded-full bg-black/10 px-5 py-2 font-medium dark:bg-white/15"
            >
              停止
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="rounded-full bg-blue-600 px-5 py-2 font-medium text-white disabled:opacity-40"
            >
              送出
            </button>
          )}
        </div>
      </form>
    </main>
  );
}
