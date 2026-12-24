"use client";

import Link from "next/link";
import { useUser } from "@/lib/useUser";

const quiet = "rounded-md transition-colors duration-150 hover:text-chalk focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ember";

/** Landing header, right side: your home when signed in, otherwise log in and sign up. */
export function AccountLinks() {
  const user = useUser();
  if (user) {
    return (
      <Link href="/home" className="inline-flex h-9 items-center rounded-[10px] border border-white/[0.12] px-3 text-chalk transition-colors duration-150 hover:bg-white/[0.06]">
        Dashboard
      </Link>
    );
  }
  return (
    <>
      <Link href="/login" className={quiet}>Log in</Link>
      <Link href="/signup" className="inline-flex h-9 items-center rounded-[10px] bg-chalk px-3 font-medium text-night transition-colors duration-150 hover:bg-white">
        Sign up
      </Link>
    </>
  );
}
