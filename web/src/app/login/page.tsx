import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthForm } from "@/components/AuthForm";

export const metadata: Metadata = { title: "Log in · Setu" };

export default function Page() {
  return <Suspense fallback={null}><AuthForm mode="login" /></Suspense>;
}
