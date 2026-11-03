// The conversation list. Presentational: every action is a callback, so chat.tsx keeps
// ownership of which conversation is active and what deleting one means.
import type { Conversation } from "@/lib/schemas";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onDelete: (id: string) => void;
  onSignOut: () => void;
}

export function ConversationSidebar({
  conversations,
  activeId,
  onSelect,
  onCreate,
  onDelete,
  onSignOut,
}: Props) {
  return (
    <aside className="flex w-64 flex-col border-r border-black/10 dark:border-white/10">
      <button
        onClick={onCreate}
        className="m-3 rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white"
      >
        + 新對話
      </button>
      <div className="flex-1 overflow-y-auto px-2">
        {conversations.map((c) => (
          <div key={c.id} className="group flex items-center">
            <button
              onClick={() => onSelect(c.id)}
              className={`flex-1 truncate rounded px-2 py-2 text-left text-sm ${
                c.id === activeId
                  ? "bg-black/10 dark:bg-white/15"
                  : "hover:bg-black/5 dark:hover:bg-white/10"
              }`}
            >
              {c.title}
            </button>
            <button
              onClick={() => onDelete(c.id)}
              className="px-2 text-black/30 opacity-0 group-hover:opacity-100 dark:text-white/30"
            >
              ✕
            </button>
          </div>
        ))}
      </div>
      <button
        onClick={onSignOut}
        className="m-3 text-left text-sm text-black/50 dark:text-white/50"
      >
        登出
      </button>
    </aside>
  );
}
