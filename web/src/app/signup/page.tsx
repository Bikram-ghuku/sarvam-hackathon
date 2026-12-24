import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthForm } from "@/components/AuthForm";

export const metadata: Metadata = { title: "Make an account · Setu" };

export default function Page() {
  return <Suspense fallback={null}><AuthForm mode="signup" /></Suspense>;
}
