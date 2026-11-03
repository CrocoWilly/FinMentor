"use client";

// Conversation-bound chat: a sidebar lists the user's conversations; the main pane shows
// the selected conversation's history (loaded from the backend) and streams new turns into
// it. This file owns the stream orchestration; the sidebar and transcript are presentational.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { Composer } from "@/components/composer";
import { ConversationSidebar } from "@/components/conversation-sidebar";
import { MessageList, toUIMessages, type UIMessage } from "@/components/message-list";
import { useConversations } from "@/hooks/use-conversations";
import { useMessages } from "@/hooks/use-messages";
import { DuplicateMessageError, streamMessage } from "@/lib/chat-stream";
import { createClient } from "@/lib/supabase/client";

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
  const messages: UIMessage[] = live.length ? live : toUIMessages(history?.items ?? []);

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
        if (ev.event === "start") {
          patchLast((m) => ({ ...m, retrievalStatus: ev.data.retrieval_status }));
        } else if (ev.event === "token") {
          patchLast((m) => ({ ...m, content: m.content + ev.data.content }));
        } else if (ev.event === "citation") {
          // Arrives before any token, so the sources are on screen during the wait.
          patchLast((m) => ({ ...m, sources: [...(m.sources ?? []), ev.data] }));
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
      <ConversationSidebar
        conversations={conversations}
        activeId={activeId}
        onSelect={select}
        onCreate={newConversation}
        onDelete={async (id) => {
          await deleteConversation(id);
          if (activeId === id) select(null);
        }}
        onSignOut={signOut}
      />

      <main className="flex flex-1 flex-col">
        <header className="border-b border-black/10 px-4 py-3 dark:border-white/10">
          <h1 className="text-lg font-semibold">FinMentor</h1>
          <p className="text-xs text-black/50 dark:text-white/50">個人 AI 財經導師</p>
        </header>

        <MessageList
          messages={messages}
          isStreaming={isStreaming}
          hasFailure={failure !== null}
          showEmptyState={!activeId}
          scrollRef={scrollRef}
        />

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

        <Composer
          value={input}
          onChange={setInput}
          onSubmit={() => send()}
          onStop={() => abortRef.current?.abort()}
          isStreaming={isStreaming}
          disabled={!activeId}
        />
      </main>
    </div>
  );
}
