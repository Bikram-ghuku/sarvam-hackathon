import type { Metadata } from "next";
import { Suspense } from "react";
import { HomeDashboard } from "./dashboard";

export const metadata: Metadata = { title: "Overview · Setu" };

export default function Page() {
  return <Suspense fallback={null}><HomeDashboard /></Suspense>;
}
