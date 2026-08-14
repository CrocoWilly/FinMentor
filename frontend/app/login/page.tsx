"use client";

// Login / sign-up. Both are Supabase's job: this page just calls its client. On success
// Supabase sets the session cookies and the middleware lets the user into the app. The
// email form toggles between signing in and signing up; sign-up relies on Supabase's own
// validation (password length, duplicate email).
import { useRouter } from "next/navigation";
import { useState } from "react";

import { createClient } from "@/lib/supabase/client";

type Mode = "signin" | "signup";

export default function LoginPage() {
  const router = useRouter();
  const supabase = createClient();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const toggleMode = () => {
    setMode((m) => (m === "signin" ? "signup" : "signin"));
    setError(null);
    setNotice(null);
  };

  const signInWithGoogle = async () => {
    setError(null);
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${window.location.origin}/` },
    });
    if (error) setError(error.message);
  };

  const submitEmail = async (e: React.SyntheticEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);

    if (mode === "signup") {
      const { data, error } = await supabase.auth.signUp({ email, password });
      setBusy(false);
      if (error) {
        setError(error.message);
        return;
      }
      // Email confirmation is disabled, so sign-up returns a session and we go straight in.
      // If a project later re-enables confirmation, there is no session yet — tell the user.
      if (data.session) {
        router.replace("/");
      } else {
        setNotice("註冊成功，請至信箱點擊確認連結後再登入。");
        setMode("signin");
      }
      return;
    }

    const { error } = await supabase.auth.signInWithPassword({ email, password });
    setBusy(false);
    if (error) setError(error.message);
    else router.replace("/");
  };

  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-center gap-6 px-6">
      <div className="text-center">
        <h1 className="text-2xl font-semibold">FinMentor</h1>
        <p className="mt-1 text-sm text-black/50 dark:text-white/50">個人 AI 財經導師</p>
      </div>

      <button
        onClick={signInWithGoogle}
        className="rounded-full border border-black/15 px-5 py-2.5 font-medium hover:bg-black/5 dark:border-white/20 dark:hover:bg-white/10"
      >
        使用 Google 登入
      </button>

      <div className="flex items-center gap-3 text-xs text-black/40 dark:text-white/40">
        <div className="h-px flex-1 bg-black/10 dark:bg-white/10" />
        或
        <div className="h-px flex-1 bg-black/10 dark:bg-white/10" />
      </div>

      <form onSubmit={submitEmail} className="flex flex-col gap-3">
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="電子郵件"
          className="rounded-lg border border-black/15 bg-transparent px-4 py-2 outline-none focus:border-blue-500 dark:border-white/20"
        />
        <input
          type="password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="密碼"
          className="rounded-lg border border-black/15 bg-transparent px-4 py-2 outline-none focus:border-blue-500 dark:border-white/20"
        />
        <button
          type="submit"
          disabled={busy}
          className="rounded-full bg-blue-600 px-5 py-2.5 font-medium text-white disabled:opacity-40"
        >
          {mode === "signin" ? "登入" : "註冊"}
        </button>
      </form>

      <button
        onClick={toggleMode}
        className="text-center text-sm text-black/50 hover:text-black dark:text-white/50 dark:hover:text-white"
      >
        {mode === "signin" ? "還沒有帳號？註冊" : "已有帳號？登入"}
      </button>

      {error && <p className="text-center text-sm text-red-500">{error}</p>}
      {notice && <p className="text-center text-sm text-green-600 dark:text-green-400">{notice}</p>}
    </main>
  );
}
