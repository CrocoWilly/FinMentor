// The scrolling transcript. Extracted from chat.tsx so the streaming logic there stays
// readable; this component is presentational and owns no state.
import { Citations } from "@/components/citations";
import { GroundingNotice } from "@/components/grounding-notice";
import type { ChatMetadata, Citation, MessageDTO, RetrievalStatus } from "@/lib/schemas";

export interface UIMessage {
  role: "user" | "assistant";
  content: string;
  metadata?: ChatMetadata;
  sources?: Citation[];
  retrievalStatus?: RetrievalStatus;
}

/** Adapts persisted messages to the view model. Lives beside UIMessage because it is the
 *  only thing that constructs one from the API shape. */
export function toUIMessages(items: MessageDTO[]): UIMessage[] {
  return items.map((m) => ({
    role: m.role === "user" ? "user" : "assistant",
    content: m.content,
    // Citations come from the stream while a turn runs and from retrieval_sources on
    // reload; both feed this field, so a refresh cannot lose the references.
    sources: m.retrieval_sources ?? undefined,
    // The same three states the stream reports, recovered from one nullable column:
    // citations -> "grounded", [] -> the search ran and matched nothing, null -> it
    // never ran, which is not a claim about the material.
    retrievalStatus:
      m.retrieval_sources == null
        ? "unavailable"
        : m.retrieval_sources.length > 0
          ? "grounded"
          : "no_match",
    // Carry the persisted metrics so the tok/s line still shows after streaming ends and
    // the view switches from the live overlay to the loaded history.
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
}

interface Props {
  messages: UIMessage[];
  isStreaming: boolean;
  hasFailure: boolean;
  showEmptyState: boolean;
  scrollRef: React.RefObject<HTMLDivElement | null>;
}

export function MessageList({
  messages,
  isStreaming,
  hasFailure,
  showEmptyState,
  scrollRef,
}: Props) {
  return (
    <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-6">
      {showEmptyState && (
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
                !hasFailure && <span className="animate-pulse">▋</span>}
            </p>
            {message.role === "assistant" && message.sources && (
              <Citations sources={message.sources} />
            )}
            {message.role === "assistant" && message.retrievalStatus === "no_match" && (
              <GroundingNotice />
            )}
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
  );
}
