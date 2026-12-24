"use client";

import { useCallback } from "react";
import type { Lang } from "@/lib/langs";
import { Orb } from "./Orb";

/** An orb driven by a made-up voice, for the home page preview. */
export function DemoOrb({ lang, size, talking = false, thinking = false }: { lang: Lang; size: number; talking?: boolean; thinking?: boolean }) {
  const level = useCallback(() => {
    if (!talking) return 0.004;
    const t = performance.now() / 1000;
    // syllables: a fast flutter inside slower phrases
    return Math.max(0, Math.sin(t * 9) * 0.5 + 0.5) * Math.max(0, Math.sin(t * 1.3)) * 0.12;
  }, [talking]);
  return <Orb lang={lang} level={level} size={size} thinking={thinking} />;
}
