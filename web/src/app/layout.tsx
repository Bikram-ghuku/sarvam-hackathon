import type { Metadata } from "next";
import {
  Figtree, Geist_Mono, Hind, Hind_Siliguri, Instrument_Serif, Noto_Sans_Gujarati, Noto_Sans_Gurmukhi,
  Noto_Sans_Kannada, Noto_Sans_Malayalam, Noto_Sans_Oriya, Noto_Sans_Tamil, Noto_Sans_Telugu,
} from "next/font/google";
import "./globals.css";

const figtree = Figtree({ variable: "--font-figtree", subsets: ["latin"] });
const hind = Hind({ variable: "--font-hind", subsets: ["devanagari"], weight: ["400", "500", "600"] });
const hindBn = Hind_Siliguri({ variable: "--font-hind-bn", subsets: ["bengali"], weight: ["400", "500", "600"] });
const instrument = Instrument_Serif({ variable: "--font-instrument", subsets: ["latin"], weight: "400" });
const mono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });
// The other Indian scripts: fetched only when a page shows text in them (preload off). next/font
// needs each call's options written out in full.
const ta = Noto_Sans_Tamil({ variable: "--font-ta", subsets: ["tamil"], weight: ["400", "500"], preload: false });
const te = Noto_Sans_Telugu({ variable: "--font-te", subsets: ["telugu"], weight: ["400", "500"], preload: false });
const gu = Noto_Sans_Gujarati({ variable: "--font-gu", subsets: ["gujarati"], weight: ["400", "500"], preload: false });
const kn = Noto_Sans_Kannada({ variable: "--font-kn", subsets: ["kannada"], weight: ["400", "500"], preload: false });
const ml = Noto_Sans_Malayalam({ variable: "--font-ml", subsets: ["malayalam"], weight: ["400", "500"], preload: false });
const pa = Noto_Sans_Gurmukhi({ variable: "--font-pa", subsets: ["gurmukhi"], weight: ["400", "500"], preload: false });
const od = Noto_Sans_Oriya({ variable: "--font-od", subsets: ["oriya"], weight: ["400", "500"], preload: false });
const scripts = [ta, te, gu, kn, ml, pa, od].map((f) => f.variable).join(" ");

export const metadata: Metadata = {
  title: "Setu · family calls in 11 Indian languages",
  description: "A voice call where each person speaks their own language and reads and hears everyone else in theirs.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en"
      className={`${figtree.variable} ${hind.variable} ${hindBn.variable} ${scripts} ${instrument.variable} ${mono.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col bg-paper text-ink">{children}</body>
    </html>
  );
}
