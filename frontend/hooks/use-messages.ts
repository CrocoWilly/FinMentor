"use client";

// A conversation's message history, loaded from the backend. `enabled` keeps the query
// idle until a conversation is selected, so we never fetch messages for a null id.
import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api";
import type { MessageDTO } from "@/lib/schemas";

interface MessageList {
  items: MessageDTO[];
  next_cursor: string | null;
}

export function useMessages(conversationId: string | null) {
  return useQuery({
    queryKey: ["messages", conversationId],
    enabled: conversationId !== null,
    queryFn: () => apiFetch<MessageList>(`/api/conversations/${conversationId}/messages`),
  });
}
