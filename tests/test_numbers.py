"""Self-corrections, spoken times and Indian grouping. No network.
    uv run python tests/test_numbers.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from setu.guard import indian_grouping, opens_with_correction, self_correct, spoken_times  # noqa: E402

CORRECT = [
    # (text, lang, expected, changed)
    ("मंगलवार को 5 बजे। नहीं नहीं, 6 बजे चेकअप है।", "hi", "मंगलवार को 6 बजे चेकअप है।", True),
    ("मंगलवार को पाँच बजे, नहीं नहीं, छह बजे चेकअप है।", "hi", "मंगलवार को छह बजे चेकअप है।", True),
    ("বাড়ির কাজের জন্য 1.5 লাখ টাকা লাগবে। না না, 2 লাখ।", "bn", "বাড়ির কাজের জন্য 2 লাখ টাকা লাগবে।", True),
    ("বাড়ির কাজের জন্য দেড় লাখ টাকা লাগবে, না না, দুই লাখ।", "bn", "বাড়ির কাজের জন্য দুই লাখ টাকা লাগবে।", True),
    ("Come at 5, no, 6 o'clock.", "en", "Come at 6 o'clock.", True),
    ("I'll be there at five, I mean six.", "en", "I'll be there at six.", True),
    # contrasts and ordinary negation stay
    ("We paid ₹40000 for the new fridge, not 50.", "en", None, False),
    ("मैं 5 बजे नहीं आऊँगा, 6 बजे आऊँगा।", "hi", None, False),
    ("দুই টাকা দেব না, তিন টাকা দেব।", "bn", None, False),
    ("उसमें सिर्फ 12,000 रुपये थे।", "hi", None, False),
]
TIMES = [
    ("ट्रेन सुबह 7:15 बजे छूटती है।", "hi", "ट्रेन सुबह सवा सात बजे छूटती है।"),
    ("2:30 पर, फिर 9:45 बजे, 6:00", "hi", "ढाई बजे पर, फिर पौने दस बजे, छह बजे"),
    ("ট্রেনটি সকাল 7:15-এ ছাড়বে।", "bn", "ট্রেনটি সকাল সোয়া সাতটায় ছাড়বে।"),
    ("10:00 টায় পৌঁছব, 1:30-এ খাব", "bn", "দশটায় পৌঁছব, দেড়টায় খাব"),
    ("The train leaves at 7:15.", "en", "The train leaves at 7:15."),
]
GROUP = [
    ("₹250000 and 40000 rupees, PIN 700019, 2026", None, "₹2,50,000 and 40,000 rupees, PIN 700019, 2026"),
    ("नहीं, नहीं, 200,000।", "hi", "नहीं, नहीं, 2,00,000।"),
    ("200,000 dollars", "en", "200,000 dollars"),
]

bad = 0
for text, lang, want, changed in CORRECT:
    got, did = self_correct(text, lang)
    if did != changed or (want and got != want):
        bad += 1; print("FAIL correct:", text, "->", got)
for text, lang, want in TIMES:
    if (got := spoken_times(text, lang)) != want:
        bad += 1; print("FAIL time:", text, "->", got)
for text, lang, want in GROUP:
    if (got := indian_grouping(text, lang)) != want:
        bad += 1; print("FAIL group:", text, "->", got)
assert opens_with_correction("না না, 2,00,000।", "bn") and not opens_with_correction("নাম কী?", "bn")
print("FAIL" if bad else "PASS")
sys.exit(1 if bad else 0)
