export type Lang = "hi" | "bn" | "en" | "ta" | "te" | "mr" | "gu" | "kn" | "ml" | "pa" | "od";

export const LANGS: Record<Lang, { name: string; native: string; glyph: string }> = {
  hi: { name: "Hindi", native: "हिन्दी", glyph: "अ" },
  bn: { name: "Bengali", native: "বাংলা", glyph: "অ" },
  en: { name: "English", native: "English", glyph: "A" },
  ta: { name: "Tamil", native: "தமிழ்", glyph: "த" },
  te: { name: "Telugu", native: "తెలుగు", glyph: "తె" },
  mr: { name: "Marathi", native: "मराठी", glyph: "म" },
  gu: { name: "Gujarati", native: "ગુજરાતી", glyph: "ગુ" },
  kn: { name: "Kannada", native: "ಕನ್ನಡ", glyph: "ಕ" },
  ml: { name: "Malayalam", native: "മലയാളം", glyph: "മ" },
  pa: { name: "Punjabi", native: "ਪੰਜਾਬੀ", glyph: "ਪ" },
  od: { name: "Odia", native: "ଓଡ଼ିଆ", glyph: "ଓ" },
};

export const LANG_ORDER: Lang[] = ["hi", "bn", "en", "ta", "te", "mr", "gu", "kn", "ml", "pa", "od"];

/** Languages whose speech Setu cuts and translates mid-sentence; the rest go a sentence at a time. */
export const CUT_LANGS: Lang[] = ["hi", "bn", "en"];
