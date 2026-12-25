"""Names and numbers check for translations.

A wrong word in a family call is mostly harmless; a wrong time, day, place or relative is not
("seven fifteen" -> 7:30, Dida -> Dada, Kolkata dropped, all seen in the day-1 spike). This
pulls those facts out of the source and the translation and compares them. No API calls.
"""
from __future__ import annotations

import re
import unicodedata

from setu.policy import norm

# --- numbers -------------------------------------------------------------------

_NUM = {
    "hi": {"एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "छे": 6,
           "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14,
           "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19, "बीस": 20,
           "पच्चीस": 25, "तीस": 30, "चालीस": 40, "पैंतालीस": 45, "पचास": 50, "साठ": 60,
           "सत्तर": 70, "अस्सी": 80, "नब्बे": 90, "पहला": 1, "पहली": 1, "दूसरा": 2, "दूसरी": 2,
           "तीसरा": 3, "तीसरी": 3, "चौथा": 4, "चौथी": 4},
    "bn": {"এক": 1, "দুই": 2, "দু": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "ছয়": 6, "ছয়": 6, "ছ": 6,
           "সাত": 7, "আট": 8, "দশ": 10, "এগারো": 11, "বারো": 12, "তেরো": 13,
           "চোদ্দ": 14, "পনেরো": 15, "ষোলো": 16, "সতেরো": 17, "আঠারো": 18, "উনিশ": 19, "কুড়ি": 20,
           "বিশ": 20, "পঁচিশ": 25, "তিরিশ": 30, "চল্লিশ": 40, "পঁয়তাল্লিশ": 45, "পঞ্চাশ": 50,
           "ষাট": 60, "সত্তর": 70, "আশি": 80, "নব্বই": 90, "প্রথম": 1, "দ্বিতীয়": 2, "তৃতীয়": 3,
           "পয়লা": 1, "দোসরা": 2, "তেসরা": 3, "চৌঠা": 4},
    "en": {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
           "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
           "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
           "eighty": 80, "ninety": 90, "first": 1, "second": 2, "third": 3, "fourth": 4,
           "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
           "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15,
           "twentieth": 20, "thirtieth": 30, "noon": 12, "midnight": 12},
}
_MULT = {"सौ": 100, "हज़ार": 1000, "हजार": 1000, "लाख": 100000, "करोड़": 10**7, "करोड": 10**7,
         "শ": 100, "শো": 100, "হাজার": 1000, "লাখ": 100000, "লক্ষ": 100000, "কোটি": 10**7,
         "hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000, "crore": 10**7}
# fractions of the hour / amount that come before the number: साढ़े सात = 7:30
_FRAC = {"साढ़े": 30, "साढे": 30, "सवा": 15, "पौने": -15, "সাড়ে": 30, "সাড়ে": 30, "সোয়া": 15,
         "সোয়া": 15, "পৌনে": -15}
_WHOLE = {"डेढ़": (1, 30), "ढाई": (2, 30), "দেড়": (1, 30), "আড়াই": (2, 30), "half": None}
_BN_SUFFIX = ("টা", "টায়", "টায়", "টার", "টি", "টে", "ই", "তে", "জন", "ের", "র", "এ")

_DIGITS = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯", "01234567890123456789")
_NUMRE = re.compile(r"\d[\d,]*(?:\.\d+)?")

_ALL_NUM = {norm(k): v for d in _NUM.values() for k, v in d.items()}
_ALL_MULT = {norm(k): v for k, v in _MULT.items()}
_ALL_FRAC = {norm(k): v for k, v in _FRAC.items()}


# words that are also ordinary words ("নয়" = "is not"): numbers only with a suffix, নয়টা
_SUFFIX_ONLY = {norm("নয়"): 9, norm("নয়"): 9}


def number_word(w: str) -> int | None:
    n = norm(w)
    if n in _ALL_NUM:
        return _ALL_NUM[n]
    for base, v in _SUFFIX_ONLY.items():
        if n != base and n.startswith(base) and n[len(base):] in {norm(x) for x in _BN_SUFFIX}:
            return v
    for suf in _BN_SUFFIX:          # দশটার, সাতটায়
        s = norm(suf)
        if n.endswith(s) and n[: -len(s)] in _ALL_NUM:
            return _ALL_NUM[n[: -len(s)]]
    return None


def numbers(text: str) -> set[float]:
    """The numbers a sentence states, as a set. Times split into hour and minute (7:15 -> 7, 15),
    so "seven fifteen", "सवा सात" and "7:15" all agree."""
    text = text.translate(_DIGITS)
    out: set[float] = set()
    for m in _NUMRE.finditer(text):
        s = m.group().replace(",", "")
        try:
            out.add(float(s))
        except ValueError:
            pass
    text = re.sub(r"(\d):(\d)", r"\1 \2", text)
    words = [w for w in re.split(r"[\s\-–]+", _NUMRE.sub(" ", text)) if w]
    i = 0
    while i < len(words):
        w = norm(words[i])
        if w in _ALL_FRAC and i + 1 < len(words) and number_word(words[i + 1]) is not None:
            h = number_word(words[i + 1])
            out |= {h - 1, 45} if _ALL_FRAC[w] < 0 else {h, _ALL_FRAC[w]}
            i += 2
            continue
        if w in {norm(k) for k in _WHOLE if _WHOLE[k]}:
            out |= set(_WHOLE[next(k for k in _WHOLE if norm(k) == w)])
            i += 1
            continue
        if w == "half" and i + 2 < len(words) and norm(words[i + 1]) == "past":
            h = number_word(words[i + 2])
            if h is not None:
                out |= {h, 30}
                i += 3
                continue
        if w == "quarter" and i + 2 < len(words) and norm(words[i + 1]) in ("past", "to"):
            h = number_word(words[i + 2])
            if h is not None:
                out |= {h, 15} if norm(words[i + 1]) == "past" else {h - 1, 45}
                i += 3
                continue
        v = number_word(words[i])
        if v is None:
            if w in _ALL_MULT and out:   # "12 हज़ार"
                pass
            i += 1
            continue
        # one number phrase: "twenty one", "बारह हज़ार", "two lakh"
        total, cur, j = 0, v, i + 1
        while j < len(words):
            nw = norm(words[j])
            nv = number_word(words[j])
            if nw in _ALL_MULT:
                cur *= _ALL_MULT[nw]
                total += cur
                cur = 0
            elif nv is not None and cur and cur % 10 == 0 and cur >= 20 and nv < 10:
                cur += nv
            else:
                break
            j += 1
        out.add(float(total + cur))
        i = j
    # digits followed by a multiplier: "12 हज़ार" -> 12000
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(\S+)", text):
        mult = _ALL_MULT.get(norm(m.group(2)))
        if mult:
            out.discard(float(m.group(1)))
            out.add(float(m.group(1)) * mult)
    return out


# --- names, places, days -------------------------------------------------------

# Each fact: the ways it is written in each language. If the source says it, the
# translation must too.
FACTS: dict[str, dict[str, list[str]]] = {
    # relatives: the words families actually use, and their plain translations
    "dida": {"hi": ["दिदा", "दीदा", "नानी"], "bn": ["দিদা", "দিদিমা"], "en": ["dida", "grandma", "grandmother", "granny", "nani"]},
    "dadi": {"hi": ["दादी"], "bn": ["ঠাকুমা", "ঠাম্মা", "দাদি", "দাদী"], "en": ["dadi", "grandma", "grandmother", "granny"]},
    "dadu": {"hi": ["दादू", "दादा", "दादाजी", "नाना"], "bn": ["দাদু", "ঠাকুরদা"], "en": ["dadu", "dada", "grandpa", "grandfather", "nana"]},
    "maa": {"hi": ["माँ", "मां", "मम्मी", "मॉम"], "bn": ["মা", "মামণি", "মাম্মি"], "en": ["mom", "mother", "maa", "mum", "mummy", "ma"]},
    "baba": {"hi": ["पापा", "पिताजी", "बाबा", "पिता"], "bn": ["বাবা", "বাপি"], "en": ["dad", "father", "papa", "baba", "daddy"]},
    "doctor": {"hi": ["डॉक्टर", "डाक्टर"], "bn": ["ডাক্তার", "ডক্টর"], "en": ["doctor", "dr"]},
    # places
    "kolkata": {"hi": ["कोलकाता", "कलकत्ता"], "bn": ["কলকাতা", "কোলকাতা"], "en": ["kolkata", "calcutta"]},
    "delhi": {"hi": ["दिल्ली"], "bn": ["দিল্লি", "দিল্লী"], "en": ["delhi"]},
    "mumbai": {"hi": ["मुंबई", "बंबई"], "bn": ["মুম্বাই", "মুম্বই"], "en": ["mumbai", "bombay"]},
    "pune": {"hi": ["पुणे", "पूना"], "bn": ["পুনে", "পুণে"], "en": ["pune", "poona"]},
    "bengaluru": {"hi": ["बेंगलुरु", "बैंगलोर", "बंगलौर"], "bn": ["বেঙ্গালুরু", "ব্যাঙ্গালোর"], "en": ["bengaluru", "bangalore"]},
    "chennai": {"hi": ["चेन्नई"], "bn": ["চেন্নাই"], "en": ["chennai", "madras"]},
    "hyderabad": {"hi": ["हैदराबाद"], "bn": ["হায়দ্রাবাদ", "হায়দরাবাদ"], "en": ["hyderabad"]},
    "patna": {"hi": ["पटना"], "bn": ["পাটনা"], "en": ["patna"]},
    "lucknow": {"hi": ["लखनऊ"], "bn": ["লখনউ"], "en": ["lucknow"]},
    "siliguri": {"hi": ["सिलीगुड़ी"], "bn": ["শিলিগুড়ি"], "en": ["siliguri"]},
    # days
    "sunday": {"hi": ["रविवार", "इतवार"], "bn": ["রবিবার", "রোববার"], "en": ["sunday"]},
    "monday": {"hi": ["सोमवार"], "bn": ["সোমবার"], "en": ["monday"]},
    "tuesday": {"hi": ["मंगलवार"], "bn": ["মঙ্গলবার"], "en": ["tuesday"]},
    "wednesday": {"hi": ["बुधवार"], "bn": ["বুধবার"], "en": ["wednesday"]},
    "thursday": {"hi": ["गुरुवार", "बृहस्पतिवार"], "bn": ["বৃহস্পতিবার"], "en": ["thursday"]},
    "friday": {"hi": ["शुक्रवार"], "bn": ["শুক্রবার"], "en": ["friday"]},
    "saturday": {"hi": ["शनिवार"], "bn": ["শনিবার"], "en": ["saturday"]},
    "day_after": {"hi": ["परसों"], "bn": ["পরশু"], "en": ["day after tomorrow", "day before yesterday"]},
    "today": {"hi": ["आज"], "bn": ["আজ", "আজকে"], "en": ["today", "tonight"]},
    # months (not "May": in English it is mostly a verb)
    "january": {"hi": ["जनवरी"], "bn": ["জানুয়ারি", "জানুয়ারী"], "en": ["january", "jan"]},
    "february": {"hi": ["फ़रवरी", "फरवरी"], "bn": ["ফেব্রুয়ারি"], "en": ["february"]},
    "march": {"hi": ["मार्च"], "bn": ["মার্চ"], "en": ["march"]},
    "april": {"hi": ["अप्रैल"], "bn": ["এপ্রিল"], "en": ["april"]},
    "june": {"hi": ["जून"], "bn": ["জুন"], "en": ["june"]},
    "july": {"hi": ["जुलाई"], "bn": ["জুলাই"], "en": ["july"]},
    "august": {"hi": ["अगस्त"], "bn": ["আগস্ট"], "en": ["august"]},
    "september": {"hi": ["सितंबर", "सितम्बर"], "bn": ["সেপ্টেম্বর"], "en": ["september"]},
    "october": {"hi": ["अक्टूबर", "अक्तूबर"], "bn": ["অক্টোবর"], "en": ["october"]},
    "november": {"hi": ["नवंबर", "नवम्बर"], "bn": ["নভেম্বর"], "en": ["november"]},
    "december": {"hi": ["दिसंबर", "दिसम्बर"], "bn": ["ডিসেম্বর"], "en": ["december"]},
}
# case endings the forms may carry: কলকাতায়, दादी को is separate, দিদাকে, Kolkata's
_SUFFIXES = ("", "s", "'s", "को", "ने", "से", "का", "की", "के", "जी", "কে", "র", "ের", "য়", "য়",
             "তে", "ে", "ও", "ই", "রা", "দের", "টা")


def _forms(fact: str, lang: str) -> list[str]:
    return [norm(f) for f in FACTS[fact].get(lang, [])]    # no word lists yet: nothing to check


def _has(words: list[str], joined: str, forms: list[str]) -> bool:
    for f in forms:
        if " " in f:
            if f in joined:
                return True
            continue
        for w in words:
            if w == f or (len(f) > 2 and w.startswith(f) and w[len(f):] in {norm(s) for s in _SUFFIXES}):
                return True
    return False


def _words(text: str) -> tuple[list[str], str]:
    ws = [norm(w) for w in re.split(r"[\s,.?!।;:\"“”\-–]+", unicodedata.normalize("NFC", text)) if w]
    ws = [w for w in ws if w]
    return ws, " ".join(ws)


def facts(text: str, lang: str) -> set[str]:
    ws, joined = _words(text)
    return {k for k in FACTS if _has(ws, joined, _forms(k, lang))}


# a fair translation of one relative word into another family's usage: दादी -> দিদা
_ALSO = {"dadi": ("dida",)}


def check(src: str, src_lang: str, out: str, tgt_lang: str) -> list[str]:
    """Problems with a translation, as short labels: [] means names and numbers survived."""
    problems = []
    a, b = numbers(src), numbers(out)
    if a != b:
        lost, added = sorted(a - b), sorted(b - a)
        if lost:
            problems.append("number " + ", ".join(f"{x:g}" for x in lost))
        if added and not lost:
            problems.append("extra number " + ", ".join(f"{x:g}" for x in added))
    ws, joined = _words(out)
    for k in facts(src, src_lang):
        # code-mixed output may keep the English or source form ("Tuesday", "Kolkata"): fine
        ok = [f for kk in (k, *_ALSO.get(k, ())) for lang in FACTS[kk] for f in _forms(kk, lang)]
        if not _has(ws, joined, ok):
            problems.append(k)
    return problems


# --- spoken English times -> digits ----------------------------------------------

_EN_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                        "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
_HOURS = "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_MINS = (r"(?:(?:twenty|thirty|forty|fifty)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?"
         r"|oh[- ](?:one|two|three|four|five|six|seven|eight|nine)"
         r"|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)")
_DAYPART = r"(?:a\.?m\.?|p\.?m\.?|o'?clock|in the (?:morning|afternoon|evening|night)|at night|tonight|sharp)"
# "at seven fifteen", "seven fifteen in the morning", "ten o'clock": only with a time cue,
# so "seven fifteen-year-olds" stays as it is
_TIME = re.compile(rf"\b(?:(at|by|around|till|until|from) )?({_HOURS})(?:[ -]({_MINS}))?(?= ({_DAYPART})\b)?", re.I)


def _en_num(w: str) -> int:
    w = w.lower().replace("-", " ").split()
    if w[0] == "oh":
        return _EN_UNITS[w[1]]
    return _EN_TENS.get(w[0], 0) + (_EN_UNITS[w[-1]] if w[-1] in _EN_UNITS else 0) if w[0] in _EN_TENS else _EN_UNITS[w[0]]


def digit_times(text: str) -> str:
    """Spoken English clock times as digits, which every Sarvam model translates exactly:
    "leaves at seven fifteen in the morning" -> "leaves at 7:15 in the morning". Spelled-out
    times come out as 7:00 or 7:30 in Hindi and Bengali otherwise."""
    def sub(m: re.Match) -> str:
        prep, hour, mins = m.group(1), m.group(2), m.group(3)
        after = text[m.end():m.end() + 30]
        cue = re.match(rf" {_DAYPART}\b", after, re.I)
        if not (cue or (prep and mins)):
            return m.group(0)                 # no sign it's a clock time
        t = str(_EN_UNITS[hour.lower()]) + (f":{_en_num(mins):02d}" if mins else "")
        return (prep + " " if prep else "") + t
    return _TIME.sub(sub, text)


# --- repair --------------------------------------------------------------------

# relatives that translation models confuse with each other, and the word to use instead.
# Families keep these words as they are ("Dida" in English), so the fix keeps them too.
FACTS["didi"] = {"hi": ["दीदी", "बहन"], "bn": ["দিদি", "বোন"], "en": ["didi", "sister"]}
_KIN = ("dida", "dadi", "dadu", "didi")
_SAY = {
    "dida": {"hi": "दिदा", "bn": "দিদা", "en": "Dida"},
    "dadi": {"hi": "दादी", "bn": "ঠাম্মা", "en": "Dadi"},
    "dadu": {"hi": "दादू", "bn": "দাদু", "en": "Dadu"},
    "didi": {"hi": "दीदी", "bn": "দিদি", "en": "Didi"},
}


def repair(src: str, src_lang: str, out: str, tgt_lang: str) -> tuple[str, list[str]]:
    """Fix relatives the model swapped (দিদা -> "Dada"). Returns (text, what was fixed)."""
    present = facts(src, src_lang)
    fixed = []
    for k in _KIN:
        if k not in present or not set(check(src, src_lang, out, tgt_lang)) & {k}:
            continue
        wrong = [norm(f) for o in _KIN if o != k and o not in present
                 for lang in FACTS[o] for f in FACTS[o][lang] if " " not in f]
        tokens = re.split(r"(\s+|[,.?!।;:\"“”\-–]+)", out)
        for i, t in enumerate(tokens):
            n = norm(t)
            hit = next((f for f in wrong if n == f or (len(f) > 2 and n.startswith(f)
                        and n[len(f):] in {norm(s) for s in _SUFFIXES})), None)
            if hit:
                word = _SAY[k][tgt_lang]
                tokens[i] = word + t[len(hit):] if n != hit else word
                out = "".join(tokens)
                fixed.append(k)
                break
    return out, fixed


_OR = ("अथवा", "या फिर", "অথবা", "বা", "or", "Or")


def tidy(out: str) -> str:
    """One clean line from a translation. On a short fragment the model sometimes lists
    alternatives on new lines ("করবা দিয়ামে, / অথবা / করবা দিয়ামে,"): keep the first one."""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return out.strip()
    keep = [lines[0]]
    for ln in lines[1:]:
        if ln.rstrip(",.।:") in _OR or ln.split()[0] in _OR:
            break
        keep.append(ln)
    return re.sub(r"\s+", " ", " ".join(keep)).strip()


# --- self-corrections ----------------------------------------------------------
# "मंगलवार को 5 बजे। नहीं नहीं, 6 बजे चेकअप है।" -> "मंगलवार को 6 बजे चेकअप है।"
# "1.5 লাখ টাকা লাগবে। না না, 2 লাখ।"           -> "2 লাখ টাকা লাগবে।"
# Only a number taken back and replaced by a number right after the marker counts.
# "₹40000, not 50" is a contrast, not a correction: "not" is never a marker.

_FIX_DOUBLE = {"hi": [("नहीं", "नहीं"), ("नही", "नही"), ("अरे", "नहीं"), ("मेरा", "मतलब")],
               "bn": [("না", "না"), ("উঁহু", "না")],
               "en": [("no", "no"), ("i", "mean"), ("sorry", "no")]}
_FIX_SINGLE = {"hi": {"नहीं", "मतलब", "सॉरी", "माफ़", "उफ़"},
               "bn": {"না", "মানে", "সরি", "উঁহু"},
               "en": {"no", "sorry", "actually", "sorry,"}}
_END = tuple(".?!।॥")


def _num_tok(w: str) -> bool:
    n = norm(w)
    if not n:
        return False
    if any(ch.isdigit() for ch in n.translate(_DIGITS)):
        return True
    return (number_word(w) is not None or n in _ALL_MULT or n in _ALL_FRAC
            or n in {norm(k) for k in _WHOLE if _WHOLE[k]})


def _span_at(tokens: list[str], i: int) -> int:
    """End (exclusive) of the run of number tokens starting at i."""
    j = i
    while j < len(tokens) and _num_tok(tokens[j]):
        j += 1
        if tokens[j - 1].rstrip().endswith((",", *_END)):
            break                                # "5 बजे।" ends the phrase at the stop
    return j


def self_correct(text: str, lang: str) -> tuple[str, bool]:
    """Keep only the value that stands when a speaker corrects a number. Returns (text, changed)."""
    toks = text.split()
    low = [norm(t) for t in toks]
    for m in range(len(toks)):
        # the marker: a double word anywhere, a single word only set off by punctuation
        size = 0
        if m + 1 < len(toks) and (low[m], low[m + 1]) in _FIX_DOUBLE.get(lang, []):
            size = 2
        elif low[m] in _FIX_SINGLE.get(lang, set()) and (
                toks[m].endswith((",", "!")) or (m and toks[m - 1].endswith((",", *_END)))):
            size = 1
        if not size:
            continue
        b = m + size
        if b >= len(toks) or not _num_tok(toks[b]):
            continue
        b_end = _span_at(toks, b)
        # the value taken back: the last number phrase in the 6 words before the marker
        a = None
        for k in range(m - 1, max(-1, m - 7), -1):
            if _num_tok(toks[k]):
                a = k
                while a > 0 and _num_tok(toks[a - 1]):
                    a -= 1
                break
        if a is None:
            continue
        a_end = _span_at(toks, a)
        if size == 1 and m - a_end > 1:
            continue        # "দুই টাকা দেব না, তিন টাকা দেব" is a contrast: a lone "না" must follow the number
        tail = [t for t in toks[b_end:] if norm(t)]
        if tail:
            # the sentence goes on after the new value: drop the old value up to it
            out = toks[:a] + toks[b:]
        else:
            # the new value ends the sentence: put it where the old one was
            stop = next((c for c in reversed(toks[-1]) if c in _END), "")
            new = [t.rstrip(",.?!।॥") for t in toks[b:b_end]]
            mid = toks[a_end:m]
            if mid:
                mid = mid[:-1] + [mid[-1].rstrip(",.?!।॥") + stop]
            else:
                new[-1] += stop
            out = toks[:a] + new + mid
        return " ".join(out), True
    return text, False


# --- times the way elders say them ---------------------------------------------
# For the voice only: "सुबह 7:15 बजे" -> "सुबह सवा सात बजे", "সকাল 7:15-এ" -> "সকাল সোয়া সাতটায়".
# Captions keep the digits, which are easier to read.

_HI_H = ["बारह", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ", "दस", "ग्यारह", "बारह"]
_BN_H = ["বারো", "এক", "দুই", "তিন", "চার", "পাঁচ", "ছয়", "সাত", "আট", "নয়", "দশ", "এগারো", "বারো"]
_BN_HT = ["বারোটা", "একটা", "দুটো", "তিনটে", "চারটে", "পাঁচটা", "ছটা", "সাতটা", "আটটা", "নটা", "দশটা", "এগারোটা", "বারোটা"]


def _hi_time(h: int, m: int) -> str | None:
    h12 = lambda x: _HI_H[x % 12]
    if m == 0:
        return f"{h12(h)} बजे"
    if m == 15:
        return f"सवा {h12(h)} बजे"
    if m == 30:
        return {1: "डेढ़ बजे", 13: "डेढ़ बजे", 2: "ढाई बजे", 14: "ढाई बजे"}.get(h, f"साढ़े {h12(h)} बजे")
    if m == 45:
        return f"पौने {h12(h + 1)} बजे"
    return f"{h12(h)} बजकर {m} मिनट"


def _bn_time(h: int, m: int) -> str | None:
    if m == 0:
        return _BN_HT[h % 12]
    if m == 15:
        return f"সোয়া {_BN_HT[h % 12]}"
    if m == 30:
        return {1: "দেড়টা", 13: "দেড়টা", 2: "আড়াইটে", 14: "আড়াইটে"}.get(h, f"সাড়ে {_BN_HT[h % 12]}")
    if m == 45:
        return f"পৌনে {_BN_HT[(h + 1) % 12]}"
    return f"{_BN_HT[h % 12]} বেজে {m} মিনিট"


def spoken_times(text: str, lang: str) -> str:
    """Clock times in the words an elder uses, for the translated voice in Hindi and Bengali."""
    if lang == "hi":
        def hi(mo):
            h, m = int(mo.group(1).translate(_DIGITS)), int(mo.group(2).translate(_DIGITS))
            return _hi_time(h, m) if h <= 23 and m < 60 else mo.group(0)
        return re.sub(r"([0-9०-९]{1,2}):([0-9०-९]{2})(?:\s*बजे)?", hi, text)
    if lang == "bn":
        def bn(mo):
            h, m = int(mo.group(1).translate(_DIGITS)), int(mo.group(2).translate(_DIGITS))
            if h > 23 or m >= 60:
                return mo.group(0)
            words = _bn_time(h, m)
            at = bool(mo.group(4)) or "য" in (mo.group(3) or "")      # "7:15-এ", "10:00 টায়": at that time
            if at and words.endswith(("টা", "টে")):
                return words[:-1] + ("ায়" if words.endswith("টা") else "য়")   # সাতটায়, আড়াইটেয়
            return words + (" এ" if at else "")
        return re.sub(r"([0-9০-৯]{1,2}):([0-9০-৯]{2})(\s*টা(?:য়|য়)?)?(-?এ)?", bn, text)
    return text


# --- amounts with Indian grouping ---------------------------------------------
_CUR = (r"(?:₹|rs\.?|inr|रुपये|रुपए|रुपया|रुपयों|টাকা|টাকার|rupees?"
        r"|ரூ\.?|ரூபாய்|రూ\.?|రూపాయలు|રૂ\.?|રૂપિયા|ರೂ\.?|ರೂಪಾಯಿ|രൂ\.?|രൂപ|ਰੁ\.?|ਰੁਪਏ|ଟଙ୍କା)")


def opens_with_correction(text: str, lang: str) -> bool:
    """Does this sentence start by taking something back? "না না, 2 লাখ।", "नहीं नहीं, 6 बजे"."""
    low = [norm(t) for t in text.split()[:2]]
    return bool(low) and (tuple(low) in _FIX_DOUBLE.get(lang, []) or low[0] in _FIX_SINGLE.get(lang, set()))


def indian_grouping(text: str, lang: str | None = None) -> str:
    """12000 टाका -> 12,000 টাকা, ₹250000 -> ₹2,50,000. Only next to a currency, so PIN codes,
    years and phone numbers are left alone."""
    def group(s: str) -> str:
        s = s.replace(",", "")
        if not s.isdigit() or len(s) < 4 or len(s) > 9:
            return s
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        return ",".join(parts + [tail])
    if lang and lang != "en":    # the translator writes 200,000; Indian readers expect 2,00,000
        text = re.sub(r"(?<![\d,])\d{1,3}(?:,\d{3}){1,2}(?![\d,])",
                      lambda m: group(m.group()) if int(m.group().replace(",", "")) >= 100000 else m.group(), text)
    text = re.sub(rf"(?i)({_CUR}\s?)(\d+(?:,\d+)*)", lambda m: m.group(1) + group(m.group(2)), text)
    return re.sub(rf"(?i)(\d+(?:,\d+)*)(\s?{_CUR})", lambda m: group(m.group(1)) + m.group(2), text)
