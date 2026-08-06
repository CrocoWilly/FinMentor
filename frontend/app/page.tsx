"use client";

// Gate 2: the user is logged in (middleware guaranteed that), but do they have a profile?
// No profile → onboarding; profile → the chat app. Gate 1 (logged in?) lives in middleware.
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Chat } from "@/components/chat";
import { useProfile } from "@/hooks/use-profile";

export default function HomePage() {
  const router = useRouter();
  const { data: profile, isLoading, isError } = useProfile();

  useEffect(() => {
    if (!isLoading && !isError && profile === null) {
      router.replace("/onboarding");
    }
  }, [isLoading, isError, profile, router]);

  if (isLoading || profile === null) {
    return (
      <main className="flex min-h-dvh items-center justify-center text-sm text-black/40 dark:text-white/40">
        載入中…
      </main>
    );
  }

  if (isError) {
    return (
      <main className="flex min-h-dvh items-center justify-center text-sm text-red-500">
        載入失敗,請重新整理。
      </main>
    );
  }

  return <Chat />;
}
