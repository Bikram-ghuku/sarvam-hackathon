import type { Lang } from "./langs";

// Backend location. In production put both behind one host (see docs/ARCHITECTURE.md)
// and set NEXT_PUBLIC_SETU_API; in development the API runs on :8000 of the same host.
export function apiBase(): string {
  const env = process.env.NEXT_PUBLIC_SETU_API;
  if (typeof window === "undefined") return env && /^https?:/.test(env) ? env : "http://localhost:8000";
  if (env === "same-origin") return window.location.origin;
  if (env?.startsWith("/")) return window.location.origin + env;   // deploy/: nginx sends /setu-api to the API
  if (env) return env;
  return `${window.location.protocol}//${window.location.hostname}:8000`;
}

export function wsBase(): string {
  return apiBase().replace(/^http/, "ws");
}

/** The web app's base path ("/setu" when deployed), for URLs Next.js doesn't prefix itself. */
export const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

const TOKEN = "setu.token";

export function getToken(): string | null {
  return typeof window === "undefined" ? null : localStorage.getItem(TOKEN);
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN, token);
  else localStorage.removeItem(TOKEN);
  window.dispatchEvent(new Event("setu-auth"));
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

/** JSON request to the Setu API, signed in when there is a token. */
export async function api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const headers = new Headers(init?.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body = init?.body;
  if (init?.json !== undefined) { headers.set("Content-Type", "application/json"); body = JSON.stringify(init.json); }
  const r = await fetch(apiBase() + path, { ...init, headers, body });
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try {
      const d = (await r.json()).detail;
      msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join(", ") : msg;
    } catch {}
    if (r.status === 401 && token) setToken(null);   // the session is gone
    throw new ApiError(msg, r.status);
  }
  return r.json();
}

export type User = { id: number; email: string; name: string; lang: Lang };
export type Kind = "call" | "checkup" | "followup";
export type CalEvent = {
  id: number; kind: Kind; title: string; who: string | null; date: string; time: string | null;
  contact_id: number | null; call_id: number | null; done: boolean;
};
export type Contact = {
  id: number; name: string; relation: string | null; lang: Lang; every_days: number | null;
  last_call?: number | null; next_due?: string | null; calls?: number;
};
export type SummaryItem = { kind: Kind; title: string; who: string | null; date: string | null; time: string | null };
export type CallCard = {
  id: number; ended: number; speakers: string[]; contact_id: number | null; langs: Lang[];
  lines: number; seconds: number | null; summary: string | null; items: number; promises: number;
  preview: { speaker: string; lang: Lang; text: string; tr_lang: Lang | null; tr_text: string | null } | null;
};
export type Dashboard = {
  user: User;
  contacts: Contact[];
  events: CalEvent[];
  calls: CallCard[];
  open_items: (SummaryItem & { call_id: number; ended: number })[];
};

export type CallRecord = {
  id: number;
  room: string;
  ended: number;
  speakers: string[];
  contact_id: number | null;
  transcript: { t: number; speaker: string; lang: string; text: string; translations: Record<string, string> }[];
  summary: null | { summary?: string; items?: SummaryItem[]; follow_ups?: string[]; promises?: string[]; dates?: string[];
    mood?: "well" | "okay" | "worried" | null };   // Sarvam Prism
};
