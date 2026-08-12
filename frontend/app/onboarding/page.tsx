"use client";

// Three-question onboarding. The answers are the same enums the backend enforces
// (lib/schemas.ts); Zod validates client-side for UX, the backend re-validates for real.
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { apiFetch } from "@/lib/api";
import {
  experienceLevels,
  learningGoals,
  preferredStyles,
  profileSchema,
  type ProfileInput,
  type ProfileResponse,
} from "@/lib/schemas";

const LABELS = {
  experience_level: {
    title: "你的理財經驗?",
    options: {
      beginner: "完全新手",
      basic_knowledge: "有基本概念",
      completed_finance_course: "上過理財課程",
    },
  },
  learning_goal: {
    title: "你最想學什麼?",
    options: {
      personal_finance: "個人理財",
      investment_basics: "投資基礎",
      financial_products: "金融商品",
      financial_news: "看懂財經新聞",
    },
  },
  preferred_style: {
    title: "偏好的講解方式?",
    options: {
      real_life_examples: "生活化例子",
      concise_bullets: "重點條列",
      mathematical_explanation: "數學推導",
    },
  },
} as const;

const FIELDS = [
  { key: "experience_level", values: experienceLevels },
  { key: "learning_goal", values: learningGoals },
  { key: "preferred_style", values: preferredStyles },
] as const;

export default function OnboardingPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [answers, setAnswers] = useState<Partial<ProfileInput>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const choose = (key: keyof ProfileInput, value: string) =>
    setAnswers((prev) => ({ ...prev, [key]: value }));

  const submit = async () => {
    const parsed = profileSchema.safeParse(answers);
    if (!parsed.success) {
      setError("請完成全部三個問題。");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const profile = await apiFetch<ProfileResponse>("/api/learning/profile", {
        method: "PUT",
        body: JSON.stringify(parsed.data),
      });
      // Seed the cache with the created profile (not invalidate-then-refetch): navigating to
      // "/" reads the profile synchronously, so the home gate never sees a stale null and
      // bounces back here. A refetch would race the navigation.
      queryClient.setQueryData(["profile"], profile);
      router.replace("/");
    } catch {
      setError("儲存失敗,請再試一次。");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-lg flex-col justify-center gap-8 px-6 py-10">
      <div>
        <h1 className="text-xl font-semibold">開始之前,讓我更認識你</h1>
        <p className="mt-1 text-sm text-black/50 dark:text-white/50">
          你的回答會用來調整解說的深度與風格。
        </p>
      </div>

      {FIELDS.map(({ key, values }) => (
        <section key={key} className="flex flex-col gap-3">
          <h2 className="font-medium">{LABELS[key].title}</h2>
          <div className="flex flex-wrap gap-2">
            {values.map((value) => {
              const selected = answers[key] === value;
              return (
                <button
                  key={value}
                  onClick={() => choose(key, value)}
                  className={
                    selected
                      ? "rounded-full bg-blue-600 px-4 py-2 text-sm font-medium text-white"
                      : "rounded-full border border-black/15 px-4 py-2 text-sm hover:bg-black/5 dark:border-white/20 dark:hover:bg-white/10"
                  }
                >
                  {LABELS[key].options[value as keyof (typeof LABELS)[typeof key]["options"]]}
                </button>
              );
            })}
          </div>
        </section>
      ))}

      <button
        onClick={submit}
        disabled={busy}
        className="rounded-full bg-blue-600 px-5 py-3 font-medium text-white disabled:opacity-40"
      >
        開始學習
      </button>

      {error && <p className="text-center text-sm text-red-500">{error}</p>}
    </main>
  );
}
