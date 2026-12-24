import type { Metadata } from "next";
import { Figtree, Geist_Mono, Hind, Hind_Siliguri, Instrument_Serif } from "next/font/google";
import "./globals.css";

const figtree = Figtree({ variable: "--font-figtree", subsets: ["latin"] });
const hind = Hind({ variable: "--font-hind", subsets: ["devanagari"], weight: ["400", "500", "600"] });
const hindBn = Hind_Siliguri({ variable: "--font-hind-bn", subsets: ["bengali"], weight: ["400", "500", "600"] });
const instrument = Instrument_Serif({ variable: "--font-instrument", subsets: ["latin"], weight: "400" });
const mono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Setu · family calls in Hindi, Bengali and English",
  description: "A voice call where each person speaks their own language and reads and hears everyone else in theirs.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en"
      className={`${figtree.variable} ${hind.variable} ${hindBn.variable} ${instrument.variable} ${mono.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col bg-paper text-ink">{children}</body>
    </html>
  );
}
