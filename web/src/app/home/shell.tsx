"use client";

import { CalendarDays, History, LayoutGrid, LogOut, Users } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import type { User } from "@/lib/api";
import { logout } from "@/lib/useUser";
import { Glyph, focus, ghost, icon } from "./kit";

const NAV = [
  { id: "overview", label: "Overview", Icon: LayoutGrid },
  { id: "calls", label: "Calls", Icon: History },
  { id: "calendar", label: "Calendar", Icon: CalendarDays },
  { id: "family", label: "Family", Icon: Users },
] as const;

/** Which section is in view, for the sidebar's active row. */
function useSection() {
  const [active, setActive] = useState("overview");
  useEffect(() => {
    const els = NAV.map((n) => document.getElementById(n.id)).filter(Boolean) as HTMLElement[];
    const io = new IntersectionObserver((entries) => {
      const seen = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (seen[0]) setActive(seen[0].target.id);
    }, { rootMargin: "-20% 0px -60% 0px" });
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);
  return active;
}

export function Shell({ user, children }: { user: User | null | undefined; children: React.ReactNode }) {
  const active = useSection();
  const router = useRouter();
  const out = async () => { await logout(); router.replace("/"); };
  return (
    <div className="min-h-screen bg-night-1 text-chalk">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[240px] flex-col border-r border-white/[0.06] bg-night px-3 pb-3 pt-4 lg:flex">
        <div className="flex h-10 items-center px-2"><Logo dark /></div>
        <nav className="mt-6 flex flex-col gap-0.5" aria-label="Dashboard">
          {NAV.map(({ id, label, Icon }) => (
            <a key={id} href={`#${id}`} aria-current={active === id ? "true" : undefined}
              className={`flex h-9 items-center gap-2.5 rounded-[8px] px-2 text-[14px] transition-colors duration-150 ${focus}
                ${active === id ? "bg-night-3 text-chalk shadow-[inset_0_1px_0_rgb(255_255_255/0.05)]" : "text-chalk-2 hover:bg-white/[0.04] hover:text-chalk"}`}>
              <Icon {...icon} className="size-4 shrink-0 text-chalk-3" />{label}
            </a>
          ))}
        </nav>
        {user && (
          <div className="mt-auto flex items-center gap-2.5 rounded-[10px] border border-white/[0.06] p-2">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-night-3 text-[13px]">
              {user.name.slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-1.5 truncate text-[14px]">{user.name}<Glyph lang={user.lang} className="size-4 text-[10px]" /></p>
              <p className="truncate text-[12px] text-chalk-3">{user.email}</p>
            </div>
            <button onClick={out} className={ghost} aria-label="Log out" title="Log out"><LogOut {...icon} /></button>
          </div>
        )}
      </aside>

      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-white/[0.06] bg-night px-4 lg:hidden">
        <Logo dark />
        {user && <button onClick={out} className={`${ghost} w-auto px-2 text-[14px]`}>Log out</button>}
      </header>

      <div className="lg:pl-[240px]">{children}</div>
    </div>
  );
}
