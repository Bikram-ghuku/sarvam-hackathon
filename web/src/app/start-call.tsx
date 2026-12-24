"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";

export function StartCall({ dark = false }: { dark?: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string>();

  async function start() {
    setBusy(true);
    setError(undefined);
    try {
      const r = await api<{ code: string }>("/api/rooms", { method: "POST" });
      router.push(`/c/${r.code}`);
    } catch (e) {
      setError(e instanceof Error && e.message !== "Failed to fetch" ? e.message : "Can't reach the Setu server");
      setBusy(false);
    }
  }

  function join(e: React.FormEvent) {
    e.preventDefault();
    const c = code.trim().toLowerCase().replace(/\s+/g, "");
    if (c) router.push(`/c/${c.includes("-") || c.length !== 7 ? c : c.slice(0, 3) + "-" + c.slice(3)}`);
  }

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      <button onClick={start} disabled={busy}
        className="h-12 rounded-[10px] bg-postmark px-5 text-[16px] font-medium text-white transition-[background-color,transform] duration-150 ease-out hover:bg-[#a23a0c] active:scale-[0.98] disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-postmark">
        {busy ? "Starting" : "Start a call"}
      </button>
      <form onSubmit={join} className={`flex h-12 items-center gap-2 rounded-[10px] border hairline pl-4 pr-1 focus-within:outline-2 focus-within:outline-postmark ${dark ? "bg-white/[0.06] text-chalk" : "bg-card text-ink"}`}>
        <label htmlFor="code" className="sr-only">Call code</label>
        <input id="code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="Have a code?"
          autoComplete="off" spellCheck={false}
          className={`min-w-0 flex-1 bg-transparent sm:w-36 sm:flex-none font-mono text-[15px] outline-none placeholder:font-sans ${dark ? "text-chalk placeholder:text-chalk-3" : "text-ink placeholder:text-ink-3"}`} />
        <button className={`h-10 rounded-lg px-3 text-[15px] font-medium transition-colors duration-150 ${dark ? "text-chalk hover:bg-white/[0.08]" : "text-ink hover:bg-raised"}`}>
          Join
        </button>
      </form>
      {error && <p role="alert" className="text-[14px] text-bad sm:basis-full">{error}</p>}
    </div>
  );
}
