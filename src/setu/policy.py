"""When to start translating: commit stable, complete-enough pieces of a sentence while the
speaker is still talking.

Stability is local agreement (as in the IWSLT 2025/26 cascades, e.g. MLLP-VRAIN's LA/LCP
policies): a word is stable once two consecutive partial transcripts agree on it and it isn't
the last word, which may still be growing ("बार" -> "बारह").

Completeness is a clause boundary. Hindi and Bengali are verb-final, so a clause that ends in a
verb or auxiliary can be translated on its own without guessing the verb. Everywhere, a
punctuation mark or a conjunction that opens the next clause is a boundary, and a long run of
stable words is committed anyway so lag stays bounded.

When the trained Laal model is present (runs/laal/laal.npz, see setu.laal) and the listener's
language is known, it replaces the hand rules for completeness: cut at the first stable word
whose readiness reaches the model's threshold, never inside a number. SETU_LAAL=0 brings the
hand rules back.
"""
from __future__ import annotations

import difflib
import os
import unicodedata

MIN_WORDS = 3          # never translate a scrap
VETO = os.environ.get("SETU_VETO", "1") == "1"   # hand rules may veto the model's cuts
VERB_END = os.environ.get("SETU_VERB_END", "1") == "1"   # hi/bn pieces must end on a verb
MAX_WORDS = {"hi": 9, "bn": 8, "en": 8}   # bound the lag on long clauses

_PUNCT = tuple(",.?!;:।॥")
_CONJ = {
    "hi": {"और", "लेकिन", "पर", "तो", "कि", "क्योंकि", "जब", "फिर", "इसलिए", "मगर", "ताकि", "वरना"},
    "bn": {"আর", "কিন্তু", "তাই", "যে", "কারণ", "তবে", "এবং", "তারপর", "যখন", "নাহলে", "যদি"},
    "en": {"and", "but", "so", "because", "then", "when", "while", "although", "though",
           "which", "if", "or", "otherwise", "since"},
}
# verbs and auxiliaries that close a clause
_VERB_WORDS = {
    "hi": {"है", "हैं", "था", "थी", "थे", "हूँ", "हूं", "हो", "गया", "गई", "गए", "दिया", "किया",
           "लिया", "सकता", "सकती", "सकते", "चाहिए", "होगा", "होगी", "रहा", "रही", "रहे", "नहीं"},
    "bn": {"আছে", "আছি", "আছেন", "ছিল", "ছিলাম", "হবে", "হয়", "হয়েছে", "গেছে", "নেই", "না",
           "চাই", "পারি", "পারব", "পারবে", "যাবে", "যাব"},
    "en": set(),
}
_VERB_SUFFIX = {
    "hi": ("ूँगा", "ूंगा", "ूँगी", "ूंगी", "ेगा", "ेगी", "ेंगे", "ोगे", "ोगी", "ाया", "ाई"),
    "bn": ("ছি", "ছে", "ছেন", "লাম", "লেন", "লে", "বো", "বে", "বেন", "তাম", "ছিলাম", "য়নি", "েছি"),
    "en": (),
}
_NOT_VERB = {"bn": {"সব", "সবে"}, "hi": set(), "en": set()}


def norm(w: str) -> str:
    """Compare words ignoring punctuation, case, nukta forms and digit scripts."""
    w = unicodedata.normalize("NFC", w).lower().strip("".join(_PUNCT) + "\"'“”‘’()-")
    w = w.replace("\u093c", "")          # Devanagari nukta: फ़ == फ
    w = w.replace("\u09bc", "")          # Bengali nukta: য় == য
    return w


def _is_number(w: str) -> bool:
    from setu.guard import _ALL_FRAC, _ALL_MULT, _WHOLE, number_word
    n = norm(w)
    return (number_word(w) is not None or any(ch.isdigit() for ch in w) or n in _ALL_MULT
            or n in _ALL_FRAC or n in {norm(k) for k in _WHOLE})


# a piece never ends on these: the next word belongs with them
# Languages the hand rules know. Which directions cut early is the cut model's call (the
# model file lists the directions it was validated on); a direction it doesn't list, or any
# direction when there is no model, outside these languages, is translated a sentence at a time.
CUT_LANGS = ("hi", "bn", "en")

_NO_END = {
    "hi": {"को", "का", "की", "के", "में", "से", "पर", "ने", "तक", "लिए", "वाला", "वाली", "बहुत",
           "मेरा", "मेरी", "मेरे", "तुम्हारा", "तुम्हारी", "आपका", "आपकी", "उसका", "उसकी",
           # seen live 2026-12-25: "मैंने कल अपना" -> "I made my own", "करवा दिया उसमें" -> garbage
           "अपना", "अपनी", "अपने", "उसमें", "इसमें", "जिसमें", "उसके", "इसके", "हमारा", "हमारी",
           "सिर्फ", "सिर्फ़", "केवल", "भी", "नहीं", "मत", "न", "ज़रा", "थोड़ा", "और", "कितना", "इतना"},
    "bn": {"জন্য", "থেকে", "দিয়ে", "দিয়ে", "সঙ্গে", "সাথে", "কাছে", "পর্যন্ত", "খুব", "আমার",
           "তোমার", "ওর", "এই", "ওই", "সেই", "মনে",
           # "ও এখনও খুব" -> the translator finished the sentence, and "nervous" was said twice
           "নিজের", "আমাদের", "তোমাদের", "ওদের", "ওনার", "তার", "শুধু", "মাত্র", "একটু", "আরও",
           "এখনও", "বড্ড", "অনেক", "কত", "এত"},
    "en": {"a", "an", "the", "on", "at", "for", "to", "of", "in", "with", "from", "by", "my",
           "your", "his", "her", "our", "their", "its", "this", "that", "very", "will", "is",
           "are", "was", "be", "not", "about", "into", "new", "i", "we", "you", "he", "she", "they",
           "just", "only", "so", "too", "really", "still", "don't", "can't", "won't", "didn't"},
}
# a piece never starts with these: they finish the verb of the word before ("बंद | करवा दिया")
_CONTINUES = {
    "hi": {"कर", "करो", "करना", "करवा", "करवाया", "करा", "कराया", "दिया", "दी", "दे", "दो", "देना",
           "लिया", "ली", "ले", "लो", "गया", "गई", "गए", "जा", "जाना", "हुआ", "हुई", "हुए", "है", "हैं",
           "था", "थी", "थे", "रहा", "रही", "रहे", "सकता", "सकती", "सकते", "चाहिए", "पड़ा", "पड़ेगा"},
    "bn": {"করে", "করো", "করা", "করেছি", "করেছে", "করিয়ে", "দিয়েছি", "দিয়েছে", "দাও", "দিও", "দেবে",
           "দেব", "নাও", "নিও", "নিয়েছি", "গেছে", "গেল", "হল", "হয়েছে", "হবে", "আছে", "ছিল", "না",
           "নেই", "যাবে", "পারবে", "পারি"},
    "en": {"not", "n't"},
}
# Bengali conjunctive participles (করিয়ে, নিয়ে) lean on the verb that follows
_NO_END_SUFFIX = {"hi": (), "bn": ("িয়ে", "িয়ে"), "en": ()}


def _bad_end(words: list[str], i: int, lang: str) -> bool:
    """Is cutting before words[i] a bad idea?"""
    w = norm(words[i - 1])
    if _is_number(words[i - 1]) or (i < len(words) and _is_number(words[i])):
        return True                          # never split a number, a time or an amount
    if i < len(words) and norm(words[i]) in _CONT_N.get(lang, ()):
        return True                          # the next word finishes this verb
    return w in _NO_END_N.get(lang, ()) or w.endswith(_NO_END_SUF_N.get(lang, ()))


_NO_END_N = {k: {norm(x) for x in v} for k, v in _NO_END.items()}
_NO_END_SUF_N = {k: tuple(norm(x) for x in v) for k, v in _NO_END_SUFFIX.items()}
_CONT_N = {k: {norm(x) for x in v} for k, v in _CONTINUES.items()}


def _verb_end(w: str, lang: str) -> bool:
    n = norm(w)
    if not n or lang not in _VERB_WORDS or n in _NOT_VERB[lang]:
        return False                         # no verb lists for this language
    return n in {norm(x) for x in _VERB_WORDS[lang]} or (len(n) >= 3 and n.endswith(tuple(norm(x) for x in _VERB_SUFFIX[lang])))


class Committer:
    """Feed it partial transcripts; it hands back pieces that are safe to translate now."""

    def __init__(self, lang: str):
        self.lang = lang
        self.reset()

    def reset(self):
        self.prev: list[str] = []
        self.done = 0               # words of the current utterance already committed
        self.parts: list[str] = []

    def feed(self, partial: str, tgt: str | None = None) -> list[str]:
        from setu import laal
        model = laal.get() if tgt and tgt != self.lang else None
        if model and not model.covers(self.lang, tgt):
            model = None
        if not model and (self.lang not in CUT_LANGS or (tgt and tgt not in CUT_LANGS)):
            return []      # no validated cut model or rules for this direction: whole sentences
        cur = partial.split()
        n = 0
        while n < min(len(cur), len(self.prev)) and norm(cur[n]) == norm(self.prev[n]):
            n += 1
        self.prev = cur
        stable = min(n, len(cur) - 1)       # the newest word may still be growing
        out = []
        ready = model(cur[:stable + model.ahead], self.lang, tgt) if model else None
        while True:
            cut = (self._boundary_model(cur, self.done, stable, ready, model.threshold) if model
                   else self._boundary(cur, self.done, stable))
            if cut is None:
                break
            out.append(" ".join(cur[self.done:cut]))
            self.done = cut
        self.parts += out
        return out

    def _boundary_model(self, words: list[str], start: int, stable: int, ready: list[float], th: float) -> int | None:
        """The first stable cut the model is confident in, at least MIN_WORDS into the piece.
        The hand rules still veto: no cut inside a number, after a word that leans on the next
        ("अपना", "খুব"), or before a word that finishes the verb ("करवा दिया")."""
        for i in range(start + MIN_WORDS, min(stable, len(ready)) + 1):
            if VETO and _bad_end(words, i, self.lang):
                continue
            if (VERB_END and self.lang in ("hi", "bn") and not words[i - 1].endswith(_PUNCT)
                    and not _verb_end(words[i - 1], self.lang)):
                continue                     # verb-final: without its verb the translator guesses one
            if _is_number(words[i - 1]) or (i < len(words) and _is_number(words[i])):
                continue                     # never split a number, a time or an amount
            if ready[i - 1] >= th:
                return i
        return None

    def _boundary(self, words: list[str], start: int, stable: int) -> int | None:
        """Index to cut at (exclusive), or None to keep listening."""
        lang = self.lang
        best = None
        for i in range(start + MIN_WORDS, stable + 1):
            w = words[i - 1]
            if _bad_end(words, i, lang):
                continue
            nxt = norm(words[i]) if i < len(words) else ""
            if w.endswith(_PUNCT) or nxt in _CONJ[lang] or _verb_end(w, lang):
                best = i                     # the latest good boundary wins
        if best is None and stable - start >= MAX_WORDS[lang]:
            best = stable
            while best > start + MIN_WORDS and _bad_end(words, best, lang):
                best -= 1
            if _bad_end(words, best, lang):
                best = None
        return best

    def finish(self, final: str) -> str:
        """The final transcript arrived: return what is left to translate, and reset.

        The final can differ from the partials (punctuation, "बारह हज़ार" -> "12,000"), so the
        committed words are aligned to it rather than counted off."""
        words = final.split()
        committed = " ".join(self.parts).split()
        self.reset()
        if not committed:
            return final
        a, b = [norm(w) for w in committed], [norm(w) for w in words]
        blocks = [m for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if m.size]
        if not blocks:
            return final
        last = blocks[-1]
        tail = len(a) - (last.a + last.size)  # committed words after the last match
        j = last.b + last.size + tail
        return " ".join(words[j:])



_STOPS = tuple(".?!।॥")


def sounds_finished(word: str, lang: str) -> bool:
    """Does a sentence that ends on this word sound complete? A full stop always; in Hindi and
    Bengali (verb-final) also a closing verb or auxiliary: "है", "था", "যাবে", "করেছি"."""
    w = word.strip()
    if w.endswith(_STOPS):
        return True
    if w.endswith((",", ";", ":")):
        return False                         # "करवा दिया, उसमें ..." goes on
    return lang in ("hi", "bn") and _verb_end(w, lang)


def same_words(a: str, b: str) -> bool:
    """Do two transcripts of the same speech say the same thing? Partials and the final differ
    in punctuation and number style ("पांच" vs "5"), so words are compared without punctuation
    and numbers by value."""
    from setu.guard import numbers

    def words(t: str) -> list[str]:
        return [n for n in (norm(w) for w in t.split()) if n and not _is_number(n)]
    return words(a) == words(b) and numbers(a) == numbers(b)
