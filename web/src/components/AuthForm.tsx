"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api, setToken, type User } from "@/lib/api";
import { LANGS, LANG_ORDER, type Lang } from "@/lib/langs";
import { Logo } from "./Logo";

const field = "h-12 w-full rounded-[10px] border border-white/[0.1] bg-white/[0.04] px-4 text-[16px] text-chalk outline-none transition-colors duration-150 placeholder:text-chalk-3 focus:border-ember/70";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const next = useSearchParams().get("next") || "/home";
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [lang, setLang] = useState<Lang>("hi");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const signup = mode === "signup";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(undefined);
    try {
      const r = await api<{ token: string; user: User }>(`/api/auth/${mode}`, {
        method: "POST", json: signup ? { name, email, password, lang } : { email, password },
      });
      setToken(r.token);
      router.replace(next.startsWith("/") ? next : "/home");
    } catch (err) {
      setError(err instanceof Error && err.message !== "Failed to fetch" ? err.message : "Can't reach the Setu server");
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-night text-chalk">
      <header className="mx-auto flex h-14 w-full max-w-[1200px] items-center px-6 md:px-8"><Logo dark /></header>
      <main className="flex flex-1 items-start justify-center px-6 pb-16 pt-12 md:items-center md:pt-0">
        <div className="w-full max-w-[420px]">
          <h1 className="font-serif text-[40px] leading-[1.05] tracking-[-0.01em]">
            {signup ? "Make an account" : "Log in"}
          </h1>
          <p className="mt-3 text-[16px] text-chalk-2">
            {signup
              ? "Your calls, their summaries and your family calendar stay with your account. The person you call never needs one."
              : "Welcome back. Your family calendar is waiting."}
          </p>

          <form onSubmit={submit} className="mt-8 flex flex-col gap-4 rounded-[18px] border border-white/[0.08] bg-white/[0.035] p-6 shadow-[inset_0_1px_0_rgb(255_255_255/0.05)] backdrop-blur-xl">
            {signup && (
              <label className="flex flex-col gap-2 text-[14px] text-chalk-2">
                Your name
                <input className={field} value={name} onChange={(e) => setName(e.target.value)} required maxLength={40} autoComplete="name" placeholder="Arjun" />
              </label>
            )}
            <label className="flex flex-col gap-2 text-[14px] text-chalk-2">
              Email
              <input className={field} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
            </label>
            <label className="flex flex-col gap-2 text-[14px] text-chalk-2">
              Password
              <input className={field} type="password" value={password} onChange={(e) => setPassword(e.target.value)} required
                minLength={signup ? 8 : undefined} autoComplete={signup ? "new-password" : "current-password"} />
              {signup && <span className="text-[13px] text-chalk-3">At least 8 characters</span>}
            </label>
            {signup && (
              <fieldset className="flex flex-col gap-2">
                <legend className="mb-2 text-[14px] text-chalk-2">You read and speak</legend>
                <div className="grid grid-cols-3 gap-2">
                  {LANG_ORDER.map((l) => (
                    <button type="button" key={l} onClick={() => setLang(l)} aria-pressed={lang === l}
                      className={`h-12 rounded-[10px] border text-[16px] transition-colors duration-150 ${lang === l ? "border-ember/70 bg-white/[0.08] text-chalk" : "border-white/[0.1] text-chalk-2 hover:bg-white/[0.05]"}`}>
                      <span lang={l}>{LANGS[l].native}</span>
                    </button>
                  ))}
                </div>
              </fieldset>
            )}
            {error && <p role="alert" className="text-[14px] text-[#f0a080]">{error}</p>}
            <button disabled={busy}
              className="mt-2 h-12 rounded-[10px] bg-postmark text-[16px] font-medium text-white transition-[background-color,transform] duration-150 hover:bg-[#a23a0c] active:scale-[0.98] disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember">
              {busy ? (signup ? "Making your account" : "Logging in") : signup ? "Make account" : "Log in"}
            </button>
          </form>

          <p className="mt-6 text-[15px] text-chalk-2">
            {signup ? "Already have an account? " : "New to Setu? "}
            <Link href={`${signup ? "/login" : "/signup"}${next !== "/home" ? `?next=${encodeURIComponent(next)}` : ""}`}
              className="text-chalk underline decoration-white/30 underline-offset-4 hover:decoration-chalk">
              {signup ? "Log in" : "Make an account"}
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
