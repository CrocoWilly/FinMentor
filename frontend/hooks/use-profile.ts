"use client";

// Fetches the current user's learning profile. A 404 is not an error here — it is the
// signal that the user still needs onboarding (design doc §7), so we translate it into
// `profile: null` rather than a thrown error.
import { useQuery } from "@tanstack/react-query";

import { ApiError, apiFetch } from "@/lib/api";
import type { ProfileResponse } from "@/lib/schemas";

export function useProfile() {
  return useQuery({
    queryKey: ["profile"],
    queryFn: async (): Promise<ProfileResponse | null> => {
      try {
        return await apiFetch<ProfileResponse>("/api/learning/profile");
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) return null;
        throw err;
      }
    },
  });
}
