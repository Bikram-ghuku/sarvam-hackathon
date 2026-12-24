"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { api, getToken, setToken, type User } from "./api";

function subscribe(cb: () => void) {
  window.addEventListener("setu-auth", cb);
  window.addEventListener("storage", cb);
  return () => { window.removeEventListener("setu-auth", cb); window.removeEventListener("storage", cb); };
}

/** The stored session token: null when signed out, undefined until the browser has been read
 *  (on the server and during hydration), so nothing redirects before we know. */
export function useToken(): string | null | undefined {
  return useSyncExternalStore(subscribe, getToken, () => undefined);
}

/** The signed-in person: undefined while checking, null when signed out. */
export function useUser(): User | null | undefined {
  const token = useToken();
  const [user, setUser] = useState<{ token: string; user: User | null }>();
  useEffect(() => {
    if (!token) return;
    let live = true;
    api<User>("/api/me").then((u) => live && setUser({ token, user: u })).catch(() => live && setUser({ token, user: null }));
    return () => { live = false; };
  }, [token]);
  if (token === undefined) return undefined;
  if (!token) return null;
  return user?.token === token ? user.user : undefined;
}

export async function logout() {
  try { await api("/api/auth/logout", { method: "POST" }); } catch {}
  setToken(null);
}
