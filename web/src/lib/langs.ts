export type Lang = "hi" | "bn" | "en";

export const LANGS: Record<Lang, { name: string; native: string; glyph: string }> = {
  hi: { name: "Hindi", native: "हिन्दी", glyph: "अ" },
  bn: { name: "Bengali", native: "বাংলা", glyph: "অ" },
  en: { name: "English", native: "English", glyph: "A" },
};

export const LANG_ORDER: Lang[] = ["hi", "bn", "en"];
