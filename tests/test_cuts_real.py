"""Early cuts on real speech: replays the partial transcripts Saaras v4 sent for 12 recorded
clips (with their timing) through the live Committer and cut model. No network.
    uv run python tests/test_cuts_real.py"""
import json, sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "src"))
from setu import policy  # noqa: E402

CLIPS = json.loads((HERE / "fixtures" / "real_partials.json").read_text())
# (clip, listener language, first piece the cut model must send before the speaker stops)
EXPECT = [
    ("hi_00", "en", "मैंने कल अपना पुराना बैंक अकाउंट बंद करवा दिया"),
    ("hi_01", "bn", "दादी डॉक्टर ने बोला है"),
    ("bn_03", "hi", "বাবা আজ ওষুধ খায়নি"),     # a "য়নি" verb: needs the nukta-safe verb check
    ("en_00", "hi", "Mom, I booked your tickets"),
]


def replay(clip, tgt):
    c = policy.Committer(clip["lang"])
    return [(t - clip["speech_end"], p) for t, text in clip["partials"] for p in c.feed(text, tgt)]


def main():
    by_id = {c["id"]: c for c in CLIPS}
    ok = True
    for cid, tgt, first in EXPECT:
        cuts = replay(by_id[cid], tgt)
        good = bool(cuts) and cuts[0][1] == first and cuts[0][0] < 0
        ok &= good
        lead = f"{-cuts[0][0]:.2f} s before the speaker stopped" if cuts else "no early piece"
        print("PASS" if good else "FAIL", f"{cid} > {tgt}: {cuts[0][1] if cuts else '-'} ({lead})")
    # bn_01 corrects itself ("দেড় লাখ ... না না, দুই লাখ"): no piece may carry the wrong amount
    for p in (p for _, p in replay(by_id["bn_01"], "hi")):
        if "দেড়" in p:
            ok = False
            print("FAIL bn_01 > hi spoke the corrected amount early:", p)
    early = sum(1 for c in CLIPS for t in ("hi", "bn", "en") if t != c["lang"] and replay(c, t))
    print(f"{early} of 24 hi/bn/en directions sent a piece before the speaker stopped")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
