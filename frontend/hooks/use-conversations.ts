"use client";

// Server state for the conversation sidebar: list + create + delete via TanStack Query.
// Mutations invalidate the list so the UI reflects the backend after each change.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api";
import type { Conversation } from "@/lib/schemas";

interface ConversationList {
  items: Conversation[];
  next_cursor: string | null;
}

export function useConversations() {
  const queryClient = useQueryClient();

  const list = useQuery({
    queryKey: ["conversations"],
    queryFn: () => apiFetch<ConversationList>("/api/conversations"),
  });

  const create = useMutation({
    mutationFn: () =>
      apiFetch<Conversation>("/api/conversations", {
        method: "POST",
        body: JSON.stringify({ title: null }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["conversations"] }),
  });

  const remove = useMutation({
    mutationFn: (id: string) => apiFetch<void>(`/api/conversations/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["conversations"] }),
  });

  return {
    conversations: list.data?.items ?? [],
    isLoading: list.isLoading,
    createConversation: create.mutateAsync,
    deleteConversation: remove.mutateAsync,
  };
}
