// Sources shown under an assistant message. Rendered as soon as the citation events
// arrive — before the first token — so a long wait still shows what the answer is
// grounded in.
import { citationLabel } from "@/lib/citations";
import type { Citation } from "@/lib/schemas";

export function Citations({ sources }: { sources: Citation[] }) {
  if (!sources.length) return null;
  return (
    <div className="mt-2 border-t border-black/10 pt-2 dark:border-white/10">
      <p className="mb-1 text-[11px] text-black/40 dark:text-white/40">本回答參考</p>
      <ul className="space-y-1">
        {sources.map((source) => (
          <li key={source.chunk_id} className="text-[11px] text-black/55 dark:text-white/55">
            <span className="font-medium">{citationLabel(source)}</span>
            {source.chunk_type === "table" && (
              // The preview is the table's header cells, so say it is a table — otherwise
              // the middots read as an odd sentence.
              <span className="ml-1 rounded bg-black/10 px-1 dark:bg-white/15">表格</span>
            )}
            <span className="block truncate text-black/40 dark:text-white/40">
              {source.preview}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
