# Setu: decisions, scores and alternatives

The newest entries are at the bottom. Every score names how it was measured. Credit amounts are in ₹ (1 credit = ₹1).

---

## 2026-12-24: Day-1 latency spike (real Sarvam, 12 clips × 2 targets)

**Setup**
- 12 Bulbul-voiced clips, 4 per language, streamed at real time in 80 ms frames.
- Speech-to-text: `saaras:v4`, fast stream, 16 kHz.
- Results: `runs/latency-20261224-201601.json`.

**Latency scores (median)**
- Speech end → translated voice start: **2.08 s** overall.
- Per direction:
  - en→hi 1.93 s, en→bn 1.96 s
  - bn→en 2.04 s, hi→en 2.08 s
  - bn→hi 2.51 s, hi→bn 2.54 s
- Stage by stage:
  - first partial transcript: 0.48 s after speech starts
  - final transcript: **0.96 s** after speech ends
  - translation: ~0.75 s (~1.3 s for hi↔bn)
  - voice, first audio out: **0.28 s**

**Quality (hand-graded)**
- 15 of 24 translations fully correct.
- `sarvam-translate:v1` errors:
  - "seven fifteen" → 7:30
  - Dida → sister / Grandpa
  - dropped Kolkata
- `mayura:v1` errors:
  - Dida → Dada
  - परशु → कल
  - leaves English words in the output

**Decision**
- `sarvam-translate:v1` for Hindi and Bengali targets: fully native script, better for elders.
- `mayura:v1` for English targets.

**Alternative considered:** translating via English. Rejected: slower, and it compounds errors.

**Cost:** ₹22.22 (logged before the ledger existed).

## Transport: WebSocket only (not WebRTC)

**Decision:** one WebSocket per person carries everything.
- Uplink: 24 kHz s16le 80 ms frames, sent only while the voice gate is open.
- Downlink: call audio as mu-law 16 kHz; translated voice as s16le 24 kHz.

**Why:** the user's call. TURN/STUN servers are the main bottleneck in WebRTC.

**Alternatives considered:**
- WebRTC with TURN: rejected by the user.
- SSE plus HTTP POST: rejected, because the downlink would have to be base64 text.

## Video removed (audio only)

**Decision:** removed JPEG frames over the WebSocket.
- Why: too slow to feel live (user feedback).
- Each person is now shown as an animated WebGL orb that follows their voice, as the user asked.

**Orb design history:**
1. Canvas blobs: "not cool enough".
2. Black glass marble: "still shit".
3. A shader with liquid light inside a dark sphere: kept.

## Raw audio only to same-language listeners

**Decision:** a listener who speaks another language hears only the translated voice. Raw audio is relayed only between speakers of the same language.

**Score (mock test):** Bengali listener got 0 raw frames; Hindi listener got 40 of 40.

## Names-and-numbers check (`src/setu/guard.py`)

**Method:**
- Extract numbers (times split into hour and minute, amounts, ordinals), relatives, places, days and months from the source and the translation, then compare.
- On a mismatch:
  1. repair a swapped relative word;
  2. if still wrong, retranslate with the other Sarvam model and keep the better result.

**Score on the 24 recorded real translations (×2 models = 48):**
- Flags 10 of 48, and all 10 are real errors.
- No false alarms after fixing code-mixed matches, hyphens and নয় ("not").
- All 10 resolved: the relative repair fixes the Dida cases; the other model fixes the rest.

**Alternative considered:** an LLM checker (sarvam-105b). Rejected for now: adds latency and cost on every line.

## Early pieces: rule-based commit policy (`src/setu/policy.py`)

**Method:**
- A word is stable once two consecutive partial transcripts agree on it (local agreement, as in the IWSLT 2025/26 cascades).
- Cut at a clause boundary:
  - punctuation
  - a Hindi/Bengali verb-final ending
  - a conjunction starting the next clause
  - or after 8–9 stable words
- Never cut inside a number, or after a function word.
- After the final transcript, retranslate the whole sentence for the screen (the "revision").

**Score: replaying the 12 real partial-transcript streams**
- The first piece is committed a median **1.4 s before speech ends** (12 of 12 clips).

**Score: mock test**
- The translated voice started **0.39 s before** the speaker finished.

**Alternatives considered:**
- Wait-k: ignores word order.
- LLM prediction of how the sentence ends: rejected, see below.

## LLM sentence prediction: rejected

**Idea:** sarvam-105b predicts the rest of the sentence, so translation can start before the speaker finishes.

**Rejected:** the user pointed out that a person speaks faster than the model can predict.

**Correction (measured later):** with reasoning off (`/v1`, `reasoning_effort: null`), sarvam-105b answers a short reply in **0.4 s**, not the 1–2 s first claimed. A guess still needs translation (~0.75 s) and voice (~0.3 s) on top, so prediction stays rejected.

## Scope: one-to-one calls

**Decision:** at most 2 people per call, so each speaker has exactly one listener language.
- Same-language pairs become a plain call (raw audio, no credits).

**Score (mock test):**
- Hindi→Bengali: captions, early pieces and voice; 0 raw frames.
- Hindi→Hindi: 40 raw frames, 0 translations.
- A third person is refused.

## Laal readiness model (in progress)

**Goal:** learn when a live transcript is ready to cut, replacing or beating the hand rules.

**Basis:** the meaning-unit detector of Zhang et al., EMNLP 2020 and ACL 2022. LAAL (Papi et al. 2022) is the latency metric.

**Alternatives weighed:**
1. Hand rules: the current baseline.
2. Logistic regression on the rule features: the cheap fallback.
3. A GRU with softmax.
4. **GRU-CRF:** the user's choice.
5. A pretrained attention encoder (IndicBERT / MuRIL): better if the data proves too small.
6. Retranslation with target-side agreement: avoids cutting entirely, ~3x translation cost. In the plan, not built.

**Known weaknesses, and the fixes in the plan:**
- Cuts depend on the target language: the model gets the target language as input.
- Labels come from a different translator than the one Setu runs: calibrate with Sarvam later.
- Training data is synthetic: record real speech later.
- A spoken piece can't be taken back.
- The CRF can only filter in streaming, not look ahead.
- The latency floor is ~1 s of API time.

**Data**
- 3,758 sentences written by sarvam-105b (₹2.81): hi 1,286, bn 1,202, en 1,270; mean 13–16 words.
- Spoken family-call style: relatives, numbers as words, self-corrections, code-mixing.
- First attempt failed: on `/v2`, reasoning used all 4,000 tokens and returned no text (₹0.20 wasted). Fixed by switching to `/v1` with reasoning off.

**Labels (oracle)**
- For every cut i: q_i = chrF(T(x[:i]) + T(x[i:]), T(x)), on normalised text.
  - T = IndicTrans2-distilled (local, MIT licence), greedy decoding, fp16, RTX 3050.
  - Input made to look like a live transcript: no punctuation, English lowercased.
- Pilot (30 sentences per language): q mostly falls between 55 and 92.
- Share of cuts labelled safe, by threshold τ:

| τ | Safe |
|---|---|
| 70 | 69% |
| 80 | 43% |
| 85 | 30% |
| 90 | 18% |

- Speed: hi→en took 34,482 translations in 463 s. All six directions: ~45–50 min.
- Setup snags:
  - The models are gated: needed an HF login plus accepting their terms.
  - IndicTrans2's code breaks on transformers ≥ 4.5x: pinned 4.44.2.

**Model details**
- Inputs: hashed character n-grams (131k buckets × 64), the rule features (9), and language embeddings.
- One-way GRU, 128 units, with a CRF on top.
- 8.5M parameters, almost all of them the n-gram table; the GRU and CRF are about 50k.
- ~1 ms per sentence on CPU.
- A numpy version for the server, so it needs no PyTorch.

**Evaluation plan**
1. Held-out 10% of sentences, split by sentence:
   - quality: chrF of the joined pieces against the whole-sentence translation;
   - latency: LAAL in words;
   - how many words before the end the first piece goes out;
   - pieces per sentence.
2. The 12 real Sarvam transcript streams: first piece in seconds relative to speech end, and quality.

Results will be appended here.

## Credits

| Item | ₹ |
|---|---|
| Spent before Laal | ≈ 23.7 |
| Laal data | 2.81 |
| **Total so far** | **≈ 26.5 of ~1977** |

**Check against the real balance (2026-12-24):** the dashboard shows **1974** remaining, against 1977 at the top-up. That's ₹3 spent since, which matches the ledger: ₹2.81 for Laal data, ₹0.20 for the two empty reasoning replies, and a few paise of probes. The ledger's estimates are accurate.

---

## 2026-12-24: The chrF oracle labels are unreliable (found after the user questioned them)

**What we measured:** the 5 directions labelled so far, about 85k cuts.

**Finding 1: the joined-halves score hides wrong first pieces**
- Of cuts labelled safe (joined chrF ≥ 85), the first piece's translation doesn't match the start of the full translation in:
  - **15–17%** for hi→en, bn→en, en→hi and en→bn;
  - **7%** for hi→bn (similar word order).
- Example: `Dadu वो छोटा |` → "Daddy, it's small". The joined score is 85, because the long, correct second half dominates.

**Finding 2: an extra first-piece chrF check (≥ 60) doesn't fix it**
- It rejects correct cuts: `पापा |` → "Papa" vs "Daddy" scores 5.
- It accepts meaning flips:
  - `দাদু আমি কালকের মধ্যে ওর fees টা জমা |` → "I'll pay his fees by tomorrow". The full sentence is "*if I don't* pay… I'll be fined". Scored 60, kept.
  - `kaku i bought fresh coriander for the |` → "I bought coriander for Kaku". Wrong.

**Conclusion:** surface overlap can't decide whether future words will change the meaning of what was already spoken.

**Proposed:** meaning labels from sarvam-105b with reasoning off.
- One call per sentence-direction, judging every cut OK / MINOR / WRONG.
- About 7.5k calls, ≈ ₹35–40.
- Validate by hand on 30 verdicts, and report how often the chrF labels agree.

**Alternatives considered:**
- Word-alignment monotonicity: still surface-level, with noisy alignments.
- LaBSE similarity: checks the piece in isolation, not whether later words change it.
- COMET: heavy, and not order-aware for this purpose.
- Keeping the chrF labels: rejected; they would teach the model unsafe cuts.

**Status:** waiting for the user's approval to spend ≈ ₹40.

## 2026-12-24: Labels from sarvam-105b instead of chrF (user's call)

**Decision (user):** have sarvam-105b write the cut labels directly, instead of judging translated pieces.

**Method:**
- Numbered live-style words, with the speaker's and listener's languages.
- Rules in the prompt: a safe cut means the piece can be translated and spoken now, and later words won't change it. Don't split names, relatives, numbers, times, verb + auxiliary, or noun phrases. Watch word order and later "not / if / but / that".
- Reasoning off (`/v1`). Six sentences per call. One line of analysis per item, then JSON.

**Pilot (24 sentence-directions, run twice):**
- Cost: ₹0.013 per call.
- Agreement between runs: 92.8% of positions; Cohen's κ = 0.44 on cuts (moderate).
- Cuts mostly sit at clause boundaries, e.g. `मम्मा मैंने सोचा था | कि exam कल है | लेकिन …`.
- Errors seen:
  - `is done or | not`: a cut right before a negation;
  - the same cut placed one word later in the other run.

**Fixes:**
- Majority vote of 3 runs (seeds 1, 2, 3).
- Hard filters: never cut before a negation (not / नहीं / मत / না…), never inside a number.

**Cost:** ≈ ₹50 for 3 × ~1,250 calls.

**Snag:** without format instructions, the reply spent all its tokens reasoning in the visible text (₹0.11 wasted). Fixed with "one line per item, then JSON" and max_tokens 2000.

**Evaluation change:** chrF can't be trusted to measure quality either. The primary safety metric is now a **wrong-piece rate**: sarvam-105b judges a sample of the pieces each method would actually speak (≈ ₹3). chrF stays as a secondary number. Latency: LAAL in words, and how early the first piece goes out.

## 2026-12-24: Lessons from SHIKRA (the user's Inter-IIT report) for labelling and evaluation

**Source:** `SHIKRA__Breaking_the_Speed__Accuracy_Trade_off…pdf`.
- **Reuse rule:** methods only. No Inter-IIT checkpoint, code or Part A data.

**Idea 1: evidence-time placement**
- From SHIKRA §3 Steps 4–5 and App. C: a word aligner (awesome-align) links target words to source words.
- A target word can't be spoken before its evidence: the running max of its linked source words.
- **Applied to our cut labels:** a cut after source word i is safe iff no alignment link crosses it.
- Properties:
  - negations and verbs at the end of a Hindi sentence make earlier cuts unsafe by construction;
  - word-order differences between directions come out automatically;
  - free (local translations plus a local aligner);
  - grounded in an actual translation rather than an LLM's opinion.
- **Supersedes:** my earlier dismissal of alignment as "too noisy".

**Idea 2: checklist judging for evaluation**
- From SHIKRA §2 and App. B: the judge writes atomic meaning points (negations, names and numbers each their own item), then grades right / wrong / missing.
- Their validation:
  - planted errors caught: 93.7% of negation flips, 98.0% of changed numbers, 90.7% of swapped names;
  - a second judge from another model family agrees;
  - humans agree with the judge 75% of the time on pairwise choices.
- **Fixes:** my circular plan of sarvam-105b judging labels that sarvam-105b wrote.

**Context number (SHIKRA Table 6, LAAL on speech):**

| System | LAAL |
|---|---|
| OpenAI realtime translate | 4.44 s |
| Gemini Live | 4.02 s |
| SHIKRA | 3.19 s |
| Streaming cascade (Gemma-4-31B, no compute time) | 2.37 s |

**Proposal (waiting for the user):**
- Labels: alignment-based crossing-free cuts as the primary target; the sarvam-105b 3-run votes as a second signal; report how far the two agree.
- Evaluation: a checklist judge, validated with planted errors first, plus a 50-item human spot check.

## 2026-12-25: Switched to alignment-based labels (user's call). sarvam-105b labelling cancelled.

**Cancelled:** the sarvam-105b runs. Run 1 was complete (7,516); run 2 partial (3,114). About ₹16 spent; the data is kept only for comparison.

**Labeller (`spike/laal/align.py`):**
- Inputs: the whole-sentence IndicTrans2 translation (live-style input).
- Aligner: mBERT (bert-base-multilingual-cased), layer-8 embeddings, softmax both ways, keep links with p > 1e-3 in both directions. This is awesome-align's extraction without fine-tuning.
- Cut rule: a cut after word i is safe iff max(target index linked to words ≤ i) < min(target index linked to words > i). A cut with no linked target on the left is unsafe.

**Pilot (60 sentence-directions):** 61% of cuts safe.
- Good: `papa | i | need fifty rupees for the bus ticket | but | my | wallet…` keeps the part Hindi reorders together.
- Too generous where word order is similar: hi→bn is labelled safe almost everywhere. The runtime minimum of 3 words limits this; the evaluation will show whether it matters.

**Bug found and fixed:**
- IndicTrans2's toolkit converts Bengali to Devanagari and can't map য় / ড় / ঢ়, so it leaked a raw `\u09BC` into outputs.
- Damage: **337 of 1,202 bn→en translations (28%)**, plus 19 in other directions.
- Fix: write them as য / ড / ঢ before translating: 8 of 8 test cases became clean. Corrupted saved translations are redone.
- Earlier work affected: the chrF label run used the corrupted bn→en translations. Moot now.

**Evaluation changes:**
- New objective safety metric, free: **unsafe-cut rate**, the share of a method's cuts that cross an alignment link on held-out sentences.
- The judge is off by default until the checklist judge is built and validated.

### Alignment labels: results (2026-12-25)

**Labelling run:** 7,497 sentence-directions labelled (19 dropped, still corrupted). 1,558 new translations, 45 s on GPU, ₹0.

Safe-cut share by direction:

| Direction | Safe cuts |
|---|---|
| bn→en | 55% |
| bn→hi | 69% |
| en→bn | 48% |
| en→hi | 49% |
| hi→bn | 69% |
| hi→en | 57% |

Translating into a language with different word order gives fewer safe cuts, as expected.

**Agreement with the sarvam-105b labels (run 1):**
- 45.3% agreement, **κ = 0.03**: no agreement beyond chance.
- Only 67% of the cuts the LLM proposed are alignment-safe, against a base rate of about 57%.
- **Conclusion:** the two labellers measure different things, and the LLM labels can't be trusted as ground truth. A human gold set is still needed to decide between them.

**Training (test set: 753 sentence-directions, 10,106 cut points):**

| Model | Test AUC | F1 at 0.5 | Precision | Recall |
|---|---|---|---|---|
| LR | 0.659 | 0.623 | 0.711 | 0.554 |
| GRU | **0.784** | 0.746 | 0.769 | 0.724 |
| GRU-CRF | 0.781 | 0.740 | 0.769 | 0.713 |

- The CRF adds nothing over the plain GRU.
- The GRU overfits after epoch 5–7; early stopping on dev AUC handles it.

**Policy evaluation (held-out text):**

| Policy | Lag (words) | Unsafe cuts | Pieces |
|---|---|---|---|
| wait for end | 6.71 | 0% | 1 |
| every 4 words | 2.23 | 46.9% | – |
| **hand rules (in production)** | 3.32 | **41.5%** | 2.59 |
| GRU @0.5 | **2.92** | **26.2%** | 3.56 |
| GRU-CRF @0.7 | 3.72 | 19.9% | 2.75 |

- GRU @0.5 beats the hand rules on both axes: lower lag and 37% fewer unsafe cuts.
- **Caveat:** "unsafe" is defined by the same labeller the model was trained on, so the comparison favours the model. Independent checks are below.

**Real Sarvam speech streams (12 clips; quality = IndicTrans2 chrF of the joined pieces against the whole sentence):**

| Policy | First piece vs speech end | Quality |
|---|---|---|
| wait for end | +0.96 s | 100 |
| hand rules | −1.33 s | 65.1 |
| GRU-CRF @0.5 | −1.05 s | **72.8** |

- The GRU-CRF gives up 0.28 s of earliness for +7.7 quality points.
- Small sample, and chrF is only a secondary measure.

**Decision pending:** whether to put the GRU (not the CRF; simpler, equal score) into `Committer` in place of the hand rules. Suggested threshold 0.5.

**Spend this step:** ₹0. sarvam-105b labelling total ₹16 before cancelling.

### More models: lookahead and MuRIL (2026-12-25)

**Correction:** the GRU already had a one-word lookahead (its input includes the next word), and the evaluation already charged that wait in the lag. So "add lookahead" became an ablation over 0, 1 and 2 words.

**Lookahead ablation (GRU, alignment labels, same split):**

| Lookahead | Test AUC | F1 at 0.5 | Precision | Recall |
|---|---|---|---|---|
| 0 words (`gru_a0`) | 0.746 | 0.698 | 0.754 | 0.650 |
| 1 word (`gru`, current) | 0.784 | 0.746 | 0.769 | 0.724 |
| 2 words (`gru_a2`) | **0.794** | 0.746 | 0.779 | 0.716 |

- The first word of lookahead is worth +0.038 AUC; the second only +0.010.
- Whether that is worth the extra wait is measured in the policy table, where lag charges the lookahead words.

**Evaluation change:**
- Lag and first-piece time now charge each policy for its own lookahead: none for every-4-words and the oracle labels, one word for the hand rules and `gru`, two for `gru_a2`.
- The every-4-words row is therefore slightly lower than in the earlier table (it was charged one word it didn't need).

**MuRIL (`spike/laal/muril.py`, google/muril-base-cased):**
- Fine-tuned on the same labels; word embeddings frozen to fit 4 GB.
- Streaming-faithful: each cut is scored from only the prefix up to the cut plus the lookahead, re-encoded from scratch as it would be on each partial.
- Running now; results below when done.

**Lookahead for the other models (test AUC):**

| Model | 0 words | 1 word | 2 words |
|---|---|---|---|
| LR | 0.644 | 0.659 | 0.659 |
| GRU | 0.746 | 0.784 | **0.794** |
| GRU-CRF | 0.743 | 0.781 | 0.783 |

- LR at 2 words is identical to LR at 1: its rule features only ever read the next word. The extra word reaches only the n-gram models.
- The CRF still adds nothing at any lookahead.
- GRU-CRF at 2 words has the best F1 at 0.5 (0.756), but its AUC barely moves.

**Policy evaluation with lookahead charged in the lag (held-out text, 753 sentence-directions; 378 s, GPU shared with MuRIL).**

Full table: `runs/laal/eval_ahead.txt`. Lag is in words; "unsafe" is the share of cuts crossing an alignment link.

Best trade-offs (lag in words, unsafe cuts):

| Policy | Lag | Unsafe |
|---|---|---|
| gru_crf_a0 @0.3 | 1.37 | 36.2% |
| gru_crf_a0 @0.5 | 1.89 | 31.6% |
| gru_a0 @0.5 | 2.40 | 27.9% |
| gru_crf_a0 @0.7 | 2.92 | 24.1% |
| gru_crf @0.7 | 3.72 | 19.9% |
| gru_a2 @0.7 | 4.40 | 17.8% |
| **For comparison:** hand rules (in production) | 3.32 | 41.5% |
| **For comparison:** every 4 words | 1.41 | 46.9% |

**Findings:**
- **Once the waiting is charged, lookahead stops paying.**
  - gru_crf_a0 @0.7 has the same lag as gru @0.5 (2.92) with fewer unsafe cuts (24.1% vs 26.2%).
  - Raising the threshold buys as much safety per word of delay as waiting for the next word does.
  - The AUC gain from lookahead is real but costs about the same lag.
- **The CRF helps at lookahead 0:** gru_crf_a0 is on or near the frontier, while gru_a0 alone is weaker. With no next word, knowing whether the last word was a cut adds information.
- **Every model dominates the hand rules.** At the hand rules' lag (about 3.3 words) the models make about 21–24% unsafe cuts instead of 41.5%.
- **lr_a0 @0.7 never fires** (= wait for the end): its scores never reach 0.7.

**Candidate for the live pipeline:** gru_crf_a0 at 0.5–0.7.
- No waiting for the next word.
- The threshold works as the latency knob.

## 2026-12-25: Decision: no human gold set (user's call)

**Decision:** human labelling is dropped.

**Consequence:** all held-out scores measure how well a model reproduces the alignment labeller, not proven safety for the listener.

**Independent checks still available:**
- the 12 real Sarvam speech streams (translation similarity);
- optionally, an automatic checklist judge (SHIKRA-style, validated with planted errors) on real translations of the pieces.

**MuRIL, lookahead 1: progress by epoch (dev AUC):**

| Epoch | Dev AUC |
|---|---|
| 1 | 0.552 (near chance; the loss only began falling late in the epoch) |
| 2 | 0.768 |

For comparison, the GRU's best dev AUC is 0.773. Epoch 3 is running.

**MuRIL, lookahead 1: final result:**
- Epoch 3 dev AUC: 0.771.
- **Test AUC: 0.778**, F1/P/R at 0.5: 0.730 / 0.767 / 0.696. Trainable parameters: 86.4M (embeddings frozen).
- Below the GRU at the same lookahead (0.784 / 0.746), and about 10× the trainable size.
- **CPU latency: 230 ms per prefix** (4 threads, 15 tokens), re-run on every partial. Partials arrive about every 200 ms, so MuRIL can't keep up on the CPU. The GRU takes about 1 ms.
- **Conclusion:** the pretrained encoder buys nothing on these labels. The labels, not model capacity, are the ceiling, which fits all models plateauing near AUC 0.78–0.79.
- MuRIL lookahead 0 and 2 runs continue for completeness (₹0, about 40 min each).

## 2026-12-25: Decision: plain GRU in the live pipeline (user's call). MuRIL dropped.

**MuRIL:**
- The lookahead 0 and 2 runs were stopped part-way: the user chose the GRU, and MuRIL is too slow for live use anyway.
- Only the MuRIL lookahead-1 result above exists.

**Model chosen:** GRU, **no lookahead**, threshold 0.5 (`gru_a0`).
- Held-out text: lag 2.40 words, unsafe 27.9%, on the lag-vs-unsafe frontier.
- No CRF, and no waiting for the next word.

**Integration:**
- `spike/laal/export.py --kind gru_a0` writes `runs/laal/laal.npz` (31.4 MB). numpy vs torch parity: max difference 1.2e-7 over 300 sentences.
- `setu/laal.py` now reads `ahead` and an optional CRF from the npz.
- `Committer.feed(partial, tgt)`:
  - when the listener's language is known and differs, it cuts at the first stable word with readiness ≥ threshold, at least MIN_WORDS=3 into the piece, never inside a number;
  - otherwise it uses the hand rules;
  - there is no MAX_WORDS forced cut in model mode;
  - `SETU_LAAL=0` restores the hand rules.
- `rooms.py` passes the other peer's language.

**Tests:** `tests/test_room_mock.py` PASS with the model active (hi→bn).

**Real Sarvam streams (12 clips × 2 targets, replayed through the server's own Committer):**

| Policy | First piece vs speech end | Quality (chrF vs whole) | Pieces |
|---|---|---|---|
| hand rules | −1.33 s | 65.1 | 2.58 |
| **live: GRU a0** | **−1.32 s** | **69.4** | 2.62 |
| GRU-CRF lookahead 1 @0.5 | −1.05 s | 72.8 | 2.46 |

The GRU a0 matches the hand rules' earliness with +4.3 quality.

**Spend:** ₹0.

**LAN server restarted with the GRU pipeline (2026-12-25):**
- Running on https://10.124.0.108:8000 with real Sarvam (mock: false); web app on :3000 (200).
- The model loads (ahead 0, threshold 0.5).
- Sample hi→en: `मम्मा मैंने सोचा था | कि exam कल है | लेकिन वो तो अगले हफ्ते है`.
- **Not yet tested:** a live two-person call on real Sarvam with the GRU.
- Correction: the MuRIL lookahead-2 run kept going after the 'stopped' note above (the queue script moved on to it once the lookahead-0 run was killed). It's now killed too. GPU idle; no MuRIL lookahead 0 or 2 results exist.

## 2026-12-25: Landing page rebuilt as a product page

**Sections:**
- **Hero:** the one-to-one preview is now Arjun (Hindi) with Dida (Bengali). The old preview showed three people; calls are one-to-one now.
- **Facts strip:**
  - 1.3 s: the first piece goes out that long before speech ends (median over 12 real clips, the GRU replay);
  - 6 directions;
  - the listener hears only one voice.
- **How it works:** the signature visual is the model's actual cuts on `मम्मा मैंने सोचा था | कि exam कल है | लेकिन वो तो अगले हफ्ते है`, then four steps (listen, cut, translate & speak, check names & numbers).
- **For families:** large script, voice, no setup.
- **Memory:** summary and follow-ups.
- **FAQ:** 5 questions, all answered from the real behaviour.
- **Closing call to action** on dark.

**Claims kept to what is measured or built.** No user counts or testimonials. Timings in the cut figure are not given as numbers.

**Checks:** tsc and eslint clean; screenshots at 1440 and 390 wide; no console errors.

## 2026-12-25: Landing page redesigned with glass (user's request, unslop pass)

**Skills:**
- The skill recommender pointed to the installed unslop (audit and direction) and design-taste-frontend.
- The frontend-design plugin overlaps them, so it was skipped.

**Direction:**
- Character: warm, unhurried, exact.
- World: an evening call at home, lamplight behind frosted glass.
- Moments: the hero call window, and the time-axis cut diagram.
- Signature: the red cut mark.

**Glass, used only where something real sits behind it.** Unslop flags decorative glass cards as a tell.
- Sticky dark-glass navigation: rgb(18 17 15 / 0.72), backdrop blur, hairline. It is the same over the dark hero and the light sections.
- Hero captions are frosted glass over Dida's orb: 52% night, blur-xl, 6% inner top highlight, no coloured shadow. The orb's light shows through the blur.

**Template tells removed:**
- The separate three-stat band became a spec row inside the hero.
- The numbered "01–04" step cards became a time-axis figure, with lanes Heard and Spoken, red cuts and a "she stops" marker, plus a 2×2 list keyed to the same lane names (Heard / Cut / Spoken / Checked).
- The duplicate dark call-to-action band merged into the footer.

**New component variants:** Caption `glass`, StartCall `dark`.

**Checks:** tsc and eslint clean; 3 renders at 1440 and 390 wide; no console errors. On mobile the timeline scrolls sideways (minimum 760 px wide).

**Fix (2026-12-25), after the user reported the landing page as broken:**
- Checked at 360, 390, 768, 1024, 1280, 1366, 1440 and 1920 px wide.
- No runtime or console errors; "Start a call" works; the server log has only old `@/lib/video` errors from before video was removed.
- Fixed:
  - On phones the orb sat hidden under the captions. It now stacks (orb, name, captions) below 640 px.
  - The page no longer runs wider than the screen at 390 and 360 px.
  - The stats row: each number now sits above its text, with no wide gaps.

## 2026-12-25: Landing redesign: live demo hero, all dark (user chose the "Live demo hero" direction, landing page only)

**New `HeroDemo` component:** an auto-playing call, looping every 10.5 s.
- Rimi speaks Bengali; her grandmother reads Hindi.
- Words appear as heard. Under each word is a readiness bar with the GRU's real score: দাদি .79, আমার .64, রেজাল্ট .75, বৃহস্পতিবার .31, বেরোবে .70, তারপর .90, আমি .89, ছুটিতে .78, বাড়ি .79.
- Ember cut marks appear where the live Committer cut (after রেজাল্ট, তারপর, বাড়ি). Hindi pieces arrive about 0.55 s after each cut.
- A timeline shows the cuts and where she stops.
- The pace is illustrative and the page says so. Reduced-motion users get the finished frame.

**Page:**
- Full dark (night ramp, ember accent), centred hero, demo below.
- Glass panels (3.5% white, blur, hairline, faint inner highlight, no coloured shadow).
- Sections:
  - Heard / Cut / Spoken, with a sticky heading;
  - **new "Names and numbers come out right" example** (দিদা → wrongly दादी → kept Dida, amount 2,500 matches);
  - for families;
  - memory;
  - questions;
  - centred closing call to action.
- The 1.3 s median claim moved into the How-it-works copy.

**Checks:** tsc and eslint clean; 1440 and 390 px; no overflow; no console errors.

**Risk found while picking the demo sentence:** the live GRU (a0 @0.5) cut `চিন্তা | কোরো না` ("worry | don't") and `আজ আমরা বাজারে | যাইনি`.
- It fires at almost every MIN_WORDS=3 boundary.
- A negation can be spoken separately from what it negates.
- **Candidate fixes:** raise the threshold to 0.7, and/or add a hard rule that never cuts when the next one or two words contain a negation (না, নি, নয়, नहीं, मत, not); the unstable next word is available live.
- **Not changed yet.**

## 2026-12-25 — Accounts, family calendar, automatic summaries

**Summaries, before:** on request only, sarvam-105b on `/v2` with reasoning on, free-text dates. Risk: reasoning could use up the token budget and return an empty reply.
**Summaries, now (`src/setu/diary.py`):** run automatically when an owned call ends. sarvam-105b on `/v1/chat/completions` with `reasoning_effort: null`, max 1200 tokens, temperature 0.2. The prompt gives the call's weekday and date so "Tuesday" or "kal" resolve to real dates. Output: JSON `{summary, items[{kind: call|checkup|followup, title, who, date, time}], promises}`. Dated items go into the calendar, linked to the call and the contact. Undated items appear under "To ask about". Guest calls are not summarised automatically. Estimated cost: about ₹0.02–0.03 per call.
**Accounts:** email and password (scrypt n=2^14, constant-time compare), bearer tokens in localStorage. We use bearer tokens rather than cookies because the web app (:3000) and the API (:8000) are different origins. The first account to sign up takes ownership of the earlier calls that had no owner; "Lol", signed up at 01:26, now owns all 29. Calls are private per user. Guests can still start and join calls without an account.
**Calendar:** contacts (language, "call every N days", so next due = last call + N), events (call, check-up, follow-up; with date, time and done). `/api/dashboard` joins these with past calls.
**Frontend:** `/login`, `/signup`, `/home` (month grid; selected-day panel with an add form; coming up over 14 days, including overdue calls; family list with Call buttons that open a room linked to that contact; to ask about). The landing header shows Log in and Sign up, or Your calendar when signed in. The call pages ask you to log in on a 401.
**Alternatives considered:** cookie sessions (rejected because of the cross-origin setup), auto-created events with no dates (rejected; they show as "To ask about" instead), Google Calendar sync (not done, would need OAuth).
**Tests:** `tests/test_accounts.py` PASS (mock mode, temporary database): signup and login validation, user isolation, contacts and events CRUD, owned rooms, mock summary into a calendar event, dashboard next-due, JSON parsing with text around it, dropping past dates and invalid times. `tests/test_room_mock.py` PASS. tsc and eslint clean. Browser check: signup, then home, then seeded events, with no console errors. No horizontal overflow at 390 px.
**Bug fixed:** the time pattern accepted "25:00"; tightened to `([01]\d|2[0-3]):MM`. During hydration `/home` sent signed-in users to the login page; the token is now `undefined` until the browser has been read.
**Server:** LAN :8000 restarted (real mode). `SETU_DB` env var added for test databases.

## 2026-12-25 — Test clips playable in any call
The 12 spike clips (`data/clips/*.wav`: Bulbul-synthesised Hindi, Bengali and English sentences with names, numbers and self-corrections; 24 kHz mono, 5–9 s each) are copied to `web/public/clips/`, with `clips.json` (id, lang, text, seconds).
In a call, **Test clip** (in the controls) opens a list with your language's clips first. Picking one decodes it in the mic's AudioContext and feeds it into the capture worklet in place of the microphone; you hear it locally too. The real mic is unplugged while the clip plays and plugged back in when it ends. The clip goes through the normal pipeline: voice gate, then STT, then cut model, then translation, then TTS. A clip in another language first sends `prefs.lang` so STT listens in that language (the speaker stays switched afterwards). The button becomes **Stop clip** while one plays. Mute is bypassed for the clip.
**Check:** two headless browsers in a mock room (fake media, WebSocket proxied to a mock server). Playing bn_00 sent `{"type":"prefs","lang":"bn"}` and then 97 frames of 80 ms, about 7.8 s of the 8.5 s clip; the gate dropped some of the leading silence. The other side saw the speaker switch to Bengali. The button went Test clip → Stop clip → Test clip. No page errors. tsc and eslint clean.
**Cost:** in real mode each play is a real utterance: about 6–9 s of STT plus translating and reading aloud one sentence.
**Paused:** the threshold 0.7 + negation guard experiment was interrupted by this request before it produced any numbers.

## 2026-12-25 — Bug: some sentences never finished (flush ignored by Sarvam STT)
**Symptom (user):** some test clips were cut off in the middle and never completed.
**Cause:** `SarvamSTT.flush()` sent `{"event":"flush"}`. Sarvam's realtime docs say flush (and speech_end) apply only with `endpointing=manual`; we use the default VAD endpointing, so the message was ignored. Finals came only when Sarvam's VAD heard `silence_duration_ms=400` of silence. The browser gate stops sending audio after 5 quiet frames (400 ms), right at that edge, so finals sometimes arrived and sometimes never did. Without a final, the last piece, the whole-sentence revision and the transcript entry never happen.
**Evidence (real STT replay, 80 ms frames in real time, browser gate simulated; ~₹0.1):**
- flush, hi_01: partials up to "…छह बजे चेकअप है", **no final** within 3 s.
- flush, hi_00 (no pause): **no final**.
- 640 ms silence padding instead, hi_00: final 0.29 s after the gate closed, complete.
- padding, hi_01: "दादी।" (final 0.13 s after the gate closed), then "डॉक्टर ने बोला है… 6 बजे चेकअप है।" (final 0.22 s after the gate closed). Both complete.
**Fix:** `SarvamSTT.flush()` now sends 8 × 80 ms of zero PCM, enough for the VAD to fire. The mock is unchanged; `tests/test_room_mock.py` PASS.
**Also found:** 4 of the 12 clips (hi_01, bn_00, bn_01, en_00) pause ≥ 400 ms at a comma, so they are split into two sentences at that comma. Each half now completes. Alternatives: a longer gate hangover plus silence_ms of 600 (+200 ms of latency on every sentence), or `endpointing=manual` driven by the browser gate. Not done.
- Server restarted with the fix (LAN :8000).

## 2026-12-25 — English mixed into Hindi/Bengali, and spoken times mistranslated
**Seen in a live call (en→bn):** "Mom, I booked your tickets for the 23rd. The train leaves at seven fifteen in the morning." → "মা, আমি 23rd-এর জন্য আপনার ticket book করে দিয়েছি। Train-টা morning seven fifteen-এ leave করে।"
**Cause 1:** the guard flagged "number 15", so the server fell back to the second model, mayura:v1, which we called with mode=code-mixed for hi/bn (it keeps English words).
**Cause 2 (the reason the guard fired):** every model and mode turns spoken "seven fifteen" into the wrong time. Same sentence, ~₹0.05 of tests:
| bn | hi |
|---|---|
| mayura formal: সকাল সাতটায় (7:00) | mayura formal: साढ़े सात (7:30) |
| mayura classic-colloquial: সাড়ে সাতটায় (7:30) + "ticket book" | mayura classic-colloquial: साढ़े सात + "ticket book" |
| sarvam-translate: সাড়ে সাতটায় (7:30) | sarvam-translate: साढ़े सात (7:30) |
| mayura modern-colloquial: same code-mixed output as code-mixed | mayura modern-colloquial: Mom… seven fifteen… leave (mixed) |
With "7:15" in the source, all four (mayura formal and sarvam-translate × bn, hi) give native text with 7:15 exact.
**Fix:**
- `guard.digit_times()` turns spoken English clock times into digits before translating and before the check. It only acts with a time cue ("at/by… seven fifteen", or "… am/pm/o'clock/in the morning"), so "seven fifteen-year-olds" and "seven fifteen rupee coins" stay as they are.
- mayura mode is now "formal" for every target. Code-mixed and modern-colloquial both mix in English.
- Hindi and Bengali STT already writes times and amounts as digits ("5 बजे", "12,000").
**Not a bug:** "।" in Hindi transcripts is U+0964 DEVANAGARI DANDA, the Hindi full stop; Bengali uses the same character.
**Checks:** the guard check on the native bn output with 7:15 returns [] (passes); test_room_mock PASS. Server restarted.

## 2026-12-25 — Live latency probe (what the listener actually gets)
Two probe clients on the live server: A streams a clip in real time with the browser's gate (80 ms frames, speech_end on close); B listens with voice on. Times are relative to the end of A's speech. 4 clips, ~1.9 credits.
| clip | early pieces | first caption | first voice | voice finished | voice length vs speech |
|---|---|---|---|---|---|
| hi_00 hi→bn | 2, **both wrong** | −2.81 s | −2.39 s | **+8.18 s** | 10.6 s vs 4.1 s |
| bn_02 bn→hi | 1 + duplicate tail | +1.17 s | +1.60 s | +7.16 s | 5.6 s vs 3.7 s |
| en_00 en→bn | split at a pause | −1.03 s | −0.61 s | +5.31 s | 5.9 s vs 4.2 s |
| bn_03 bn→en | none | +1.27 s | +1.72 s | +4.29 s | 2.6 s vs 2.6 s |
**Breakdown, bn_03 (no early pieces):** gate 0.4 s + STT final → +0.46 s; translate 0.8 s → +1.27 s; TTS first audio 0.45 s → +1.72 s; then the voice plays at normal speed.
**What makes it feel long:**
1. Wrong early pieces get spoken and can't be taken back. hi_00 cut after "मैंने कल अपना" → "আমি গতকাল নিজেরটা বানিয়েছি" ("I made my own yesterday"), and the fragment "करवा दिया, उसमें सिर्फ" → garbage with newlines ("করবা দিয়ামে,\n\nঅথবা\nকরবা"). The listener hears 10.6 s of voice for 4.1 s of speech. The correct revision is shown as a caption but not spoken.
2. A duplicate tail: bn_02 says "घबराया हुआ" twice (the early piece plus the rest after the final).
3. Normal-speed TTS: the voice can't finish before its own length after it starts.
4. Fixed overhead of ~1.7 s to first voice without early pieces (gate 0.4 + translate 0.8 + TTS 0.45).
**Candidate fixes (not done yet):** stricter early cuts (threshold 0.7 + negation guard, still untested); never speak a fragment whose translation looks broken (newlines, script mix); fix the duplicate tail in `Committer.finish`; Bulbul pace 1.15–1.25; a persistent TTS socket (saves the handshake); collapse whitespace in translations.

## 2026-12-25 — Dashboard redesign (unslop), past calls merged in
**Ask:** no separate Past calls page; everything on one professional dashboard; UI and backend only.
**Audit of the old screens:**
- Past calls was a separate light-theme page in a narrow column.
- The dashboard had a top bar instead of a sidebar and glass blur on flat backgrounds.
- Ember was used on everything (due calls, text, buttons).
- A serif month title made the calendar the whole product, and nothing showed what was said in calls.
- The right column was four look-alike cards.
**Direction:** the product is translated family calls plus what was said and planned. Character: attentive, warm, unhurried. World: the inland letter (existing paper, ink and postmark tokens; warm night ramp in the app). Moment: the latest call's summary as a paper letter with a postmark date stamp. Signature: the two-script line (what was said in the speaker's script over its translation, with a language glyph অ/अ/A).
**Layout (`/home`):**
- 240 px sidebar (Overview, Calls, Calendar, Family; scroll-spy; account and log out) or a top bar on phones.
- Header: "Overview" with the date, and one primary action, Start a call.
- 4 number cards: calls this week vs last, due or late, next 7 days, to ask about.
- Calls: the latest call as a letter, the rest as rows (summary or two-script preview, date, length, lines, show all), beside Coming up (agenda by day, with Call or done), To ask about, and Family.
- Calendar: month grid with kind dots and the selected day's panel with an add form.
**Call drawer:** a right-hand sheet via `?call=ID`. It has the summary on paper (items with kind dot and date, promises), the whole transcript in both scripts with timestamps, Summarise for older calls, and Delete call (two steps).
**Removed:** the glass blur in the app; ember is now only for today, calls, due or late, and the postmark.
**Routes:** `/calls` redirects to `/home#calls`; `/calls/ID` redirects to `/home?call=ID`. `AppHeader`, `call-list` and `call-detail` deleted. Landing and call-end links point to the dashboard; the landing link reads "Dashboard".
**Backend:**
- `/api/dashboard` calls are now cards: langs, lines, seconds, a two-script preview, summary, item and promise counts.
- New `DELETE /api/calls/{id}` (also removes calendar items made from that call; per-user).
- `test_accounts.py` extended and PASS.
**Fixes found while checking:**
- Call names now leave out the account holder ("Dida", not "Arjun and Dida").
- "Called today" for a call from last night: now counts calendar days.
- The day panel no longer stretches; calendar cells show who, not the time.
- The add-family field was squashed.
**Checks:** tsc and eslint clean. Mock server with seeded data at 1440, 1024 and 390: no overflow, no console errors. The drawer opens from the letter, old `/calls/2` links open the drawer, Escape closes it. LAN server restarted.

## 2026-12-25 — Landing page shows measured latency
Removed the claim "first words went out a median 1.3 s before the speaker finished". It came from the offline replay and measured when the first text piece was committed, not when the listener heard anything, so it overstated speed.
New section `#latency`, "How long the other person waits" (`web/src/components/Latency.tsx`), between How it works and Checks, with a "Timings" nav link:
- A timeline chart for the 4 live-probe sentences, on an axis from −5 to +9 s around the moment the speaker stops: speech bar, translated-voice bar (ember), first-caption tick, mono figures, and a plain note per sentence. The notes include the failures (wrong early pieces spoken; the repeated last word).
- "Where 1.7 s goes" for bn_03: pause 0.40, final transcript 0.06, translation 0.81, voice start 0.45.
- Caveats on the page: 4 sentences, synthesised voices, fixes in progress.
FAQ gained "How long does the other person wait?" with the same numbers. The How it works copy now links to the timings.
**Checks:** eslint and tsc clean; 1440 and 390 wide: no overflow, no console errors.

## 2026-12-25 — Ideas: latency, numbers, quality (proposed, none built)
Baseline (bn_03, no early pieces): pause 0.40 + final transcript 0.06 + translate 0.81 + TTS start 0.45 = 1.72 s, then normal-speed playback.
**Latency:**
- L1 local IndicTrans2 for early pieces, Sarvam for the final line (−0.6 s per piece).
- L2 speculative translate after 200 ms of quiet (−0.3 to −0.4 s).
- L3 verb-final early end of sentence, 200 ms vs 400 ms (−0.2 s).
- L4 keep TTS and STT sockets open from join (−0.2 to −0.3 s).
- L5 Bulbul pace 1.15–1.2 (−15 to 20% of the end time).
- L6 speak only confident early pieces, voice a short correction if the revision changes the meaning.
- L7 cut stale voice when the listener talks.
- L8 per-family translation and TTS cache.
- L9 race both translation models on short pieces.
**Numbers:**
- N1 typed placeholders for amounts, times, dates and phone numbers in all 3 languages (Indian forms डेढ़/ढाई/सवा/पौने/সাড়ে/সোয়া/lakh/crore), translated around and written back.
- N2 render as elders say it (सवा सात बजे, ढाई लाख).
- N3 self-correction detection ("नहीं नहीं", "না না", "I mean") so only the corrected value is spoken and remembered.
- N4 never commit before multiplier words.
- N5 numbers in both scripts in captions, with a "say it slowly" button.
- N6 per-listener digit script.
**Quality:**
- G1 speaker_gender to translate.
- G2 आप/তুমি by relation.
- G3 voice chosen by speaker gender and age.
**Recommended order:** L2+L3+L4+L5 (about −0.7 to −1.0 s), then N1+N3, then L1. Re-probe afterwards and update the landing page timings.
**Decision (2026-12-25):** no GPU at runtime. The user can't assume a big GPU, so L1 (local IndicTrans2 on the GPU for early pieces) is dropped. A CPU variant (distilled 200M IndicTrans2, 8-bit for CPU, ~1 GB RAM for 3 pair models, latency unmeasured, guessed 0.15–0.3 s per piece) isn't worth the deployment weight. The live server already needs no GPU: the cut model is numpy on CPU, everything else is Sarvam. Remaining plan: L2+L3+L4+L5 first, then N1+N3.

## 2026-12-25 — Latency batch L2–L5 and the WebSocket benchmark
**Built:**
- L4: one Bulbul socket per language, reused across sentences and opened when the call has two people (`engines._Voice`, `Room.prewarm`).
- L5: Bulbul `pace` 1.15 (`SETU_TTS_PACE`). A probe at 1.2 cut a sentence from 3.43 s to 2.36 s.
- L2: speculative translation at 240 ms of quiet, using the browser's new `speech_pause`/`speech_resume` signals.
- L3: early end of sentence when the partial sounds finished (`policy.sounds_finished`).
**L2/L3 result:** speculation hit 1 in 10, and early end never fired. At 240 ms the live partial still lags the audio ("Between leaves at seven", "…মনে করিয়ে দ"). Each miss costs 2 extra translate calls. **Both now off by default** (`SETU_SPECULATE`, `SETU_EARLY_END`); the code is kept.
**Bug found by the benchmark (pre-existing):** the fragment "करवा दिया उसमें" made sarvam-translate ramble ("করবা দিয়ামে, / অথবা / করবা দিয়ামে,") or hang for 9 s+. The commit worker awaits pieces in order, so the rest of the sentence and its revision never reached the listener (3 of 6 hi_00 runs). **Fix:** deadlines in the commit worker (early piece 2.5 s, then dropped and covered by the revision; last/revision 6 s), plus `guard.tidy`, which keeps the first line and stops at "or/অথবা/अथवा". Also added a `_spawn` done-callback that logs task crashes.
**Benchmark method:** audio in and audio out over Setu's WebSockets. The speaker client sends 80 ms frames in real time with the browser's gate logic; the listener client times the translated voice frames and saves them to WAV (`scratchpad/bench/`). Cache off (`SETU_NO_CACHE=1`).
**Results, seconds from speaker stop, mean of 2 runs (before → after):**
| clip | voice starts | voice ends |
|---|---|---|
| hi_00 hi→bn | −2.39 → −1.31 | +8.18 → +5.22 |
| en_00 en→bn | −0.61 → −0.74 | +5.31 → +4.94 |
| bn_02 bn→hi | +1.60 → +1.53 | +7.16 → +5.65 |
| bn_03 bn→en | +1.72 → +1.97 (1.63 / 2.31) | +4.29 → +4.22 |
The voice ends 0.1–3.0 s sooner: pace 1.15, and the garbled piece is no longer spoken. **The start of the voice didn't improve:** Bulbul's first audio varies 0.36–0.96 s between runs, which swamps the ~0.1–0.2 s saved by reusing the socket. The landing page section and FAQ now show these numbers.
**Still open:** wrong early pieces still spoken ("I made my own"); the last word spoken twice (bn_02).
Spend: about 17 credits on this batch (estimate 58.0 → 75.4).

## 2026-12-25 — Orb colours random
Orb no longer uses a fixed palette per language (hi saffron, bn red-violet, en blue). Each orb picks a random base hue plus two neighbours when it appears (`Orb.tsx` `randomPalette`), so its colour stays steady during a call. Two page loads gave orange-gold, then magenta-teal.

## 2026-12-25 — Early-piece fixes: vetoes, threshold 0.6, verb-final cuts
**Cause, from live transcripts:** the GRU cut model ignored the hand rules' no-end list, so pieces ended on "खुब/খুব" (bn_02: the translator completed "very…nervous", then "nervous" was translated again: the doubled word) and on "अपना"/"उसमें" (hi_00: "I made my own", garbage).
**Changes (policy.py, laal.py):**
- The hand rules now veto model cuts (`SETU_VETO`).
- No-end list extended (अपना, उसमें, सिर्फ, नहीं, নিজের, শুধু, এখনও …).
- New `_CONTINUES`: never cut before a word that finishes the verb ("बंद | करवा दिया").
- Threshold 0.6 (`SETU_LAAL_TH`).
- hi/bn pieces must end on a verb or punctuation (`SETU_VERB_END`).
**Offline replay, 12 real clips × 2 targets, local translator (first piece vs speech end, chrF vs whole-sentence translation, pieces):**
| setting | first piece | chrF | pieces |
|---|---|---|---|
| before (0.5, no veto) | −1.32 | 69.4 | 2.62 |
| veto 0.5 | −1.20 | 71.3 | 2.21 |
| veto 0.6 | −1.03 | 78.4 | 1.96 |
| veto 0.7 | −0.77 | 79.0 | 1.79 |
| veto 0.8 | +0.94 | 89.4 | 1.38 |
| no veto 0.7 | −0.77 | 79.1 | 2.00 |
| veto + verb-end 0.5 | +0.88 | 87.7 | 1.50 |
| **veto + verb-end 0.6 (chosen)** | +0.88 | 88.8 | 1.42 |
(wait for the end: +0.96, 100)
**Live, veto 0.6 without verb-end (2 runs):** the doubled word was gone, but hi_00 still opened with a wrong piece ("मैंने कल अपना पुराना" → "I bought my old one").
**Live, chosen setting (1 run), voice start / end:**
| clip | voice start | voice end |
|---|---|---|
| hi_00 | +2.05 | +7.64 |
| bn_02 | +2.13 | +5.41 |
| en_00 | −0.72 | +4.76 |
| bn_03 | +1.63 | +4.16 |
All translations correct. **Trade-off:** long single-verb hi/bn sentences now go out whole (hi_00 ends 2.4 s later than with wrong pieces). Landing page and FAQ updated. Spend estimate 75.4 → 82.4.

## 2026-12-25 — Numbers for elders (N1–N3) and speaker gender (G1, G3)
**Self-corrections (N3), `guard.self_correct`:**
- A number taken back with a marker (नहीं नहीं / না না / no, no / I mean; a lone नहीं/না/no only right after the number and set off by a comma) followed by a number keeps only the new value.
- "मंगलवार को 5 बजे। नहीं नहीं, 6 बजे चेकअप है।" → "मंगलवार को 6 बजे चेकअप है।"
- Contrasts are untouched: "₹40000, not 50"; "দুই টাকা দেব না, তিন টাকা দেব".
- Applied before translation; captions show "used the corrected number".
**Across sentences:** STT often makes the correction its own sentence ("না না, 2,00,000।"). If a sentence opens with a marker within 10 s, it is joined to the previous one and corrected. The joined sentence becomes a revision of the caption; the old line is marked `superseded`, so the summary, call cards and call detail skip it.
**Live:** hi_01 → "…checkup is on Tuesday at 6 o'clock"; bn_01 → revision "…2,00,000 रुपये चाहिए", old line superseded; en_01 contrast kept ("₹40,000 दिए, 50 नहीं").
**Spoken times (N2), voice only:** `spoken_times`: 7:15 → सवा सात बजे / সোয়া সাতটায়; 2:30 → ढाई; 9:45 → पौने दस. Captions keep the digits.
**Indian grouping:** next to a currency (12000 टাকা → 12,000; ₹250000 → ₹2,50,000), plus Western-grouped ≥1 lakh in hi/bn output (200,000 → 2,00,000). PIN codes, years and phone numbers are left alone.
**Gender (G1, G3):**
- The join form asks "Translate me as: a woman / a man". This is sent as the `gender` query parameter, which drives Sarvam translate's `speaker_gender` and the voice (shubh male, ishita female; the voice socket pool is keyed by language and speaker).
- **Finding:** with no `speaker_gender`, en→hi came out feminine ("मैं कल आऊंगी"), so male users had been feminised.
**Not done: G2 आप/তুমি by relation.** Sarvam translate has no honorific option (`mode` is formal-only for sarvam-translate), and rewriting with sarvam-105b would add a model call per line.
**Seen, not ours:** sarvam-translate renders "বাড়ির কাজের জন্য" (for house work) as "शादी के लिए" / "किराए के लिए".
**Tests:** `tests/test_numbers.py` (PASS); mock room and accounts tests PASS. Spend estimate 82.4 → 84.7.

## 2026-12-25 — Join with code on the dashboard
The Overview header has a "Code or link" field and a Join button next to Start a call (`JoinWithCode` in dashboard.tsx). It accepts q3m-rxmw, Q3M RXMW or a pasted invite link, and checks `GET /api/rooms/{code}` before navigating. Messages: "A code looks like q3m-rxmw", "No call with that code. It may have ended", "That call already has two people". Browser check at 1440 and 390: all three cases right, no overflow, no console errors.

## 2026-12-25 — Latency ideas round 2: decision
Rejected by user as sloppy: (6) showing provisional captions while waiting for the verb (perceived latency only), (7) extra clause-boundary cuts before the sentence ends.
Still on the table: (1) phrase table and cached voice for short replies, (2) warm the translate connection, (3) flush speech-to-text on speech_pause, (4) lower the voice buffer and play the first chunk at once, (5) pick the faster translator per language pair. Racing two translators (8) is held back for credit cost.

## 2026-12-25 — Latency round 2: results
User picked: (1) phrase caching yes, (2) warm translate connection no, (3) STT early finish if supported, (4) voice start sooner yes, (5) per-pair translator timing no (costs time).

**(3) Manual STT endpointing.** Sarvam's realtime STT supports endpointing=manual with speech_start/speech_end (flush is manual-only). Partials still stream in manual mode.
- Probe (hi_00, STT alone): VAD final 0.85 s after speech stopped; manual final 0.2-0.3 s after speech_end/flush.
- Live A/B through the full pipeline (bench_ws, same session, cache off), final transcript after speech stopped:

| Clip | VAD (today) | Manual |
|---|---|---|
| hi_00 | +0.59 | +0.58 |
| bn_02 | +0.56 | +0.62 |
| en_00 (2nd sentence) | +0.44 | +0.40 |
| bn_03 | +0.54 | +0.62 |

No gain live: the live VAD path (400 ms silence + 640 ms padding) already finalises as fast as the browser gate + speech_end. Reverted; kept a note in SarvamSTT.flush. Not worth the extra fallback logic.

**(4) Voice start.** Bulbul max_chunk_length 150 vs 50: first audio 0.34 vs 0.36 s (hi), 0.34 vs 0.35 s (en). No effect; min_buffer_size is already the minimum (30) and we flush whole text. Bulbul's floor is ~0.34 s. Browser voice jitter buffer 0.05 -> 0.02 s (chunks arrive faster than real time).

**(1) Phrase cache.** Translations were already cached on disk. Added a voice cache for short replies (<=40 chars, <=4 words), keyed by text, language, speaker and pace; only saved when the sentence finished cleanly; off under SETU_NO_CACHE. Live check "ठीक है": first 534 ms to first audio, second 0 ms. A repeated short reply now skips both translate and Bulbul.

Note: translate latency varied run to run (final -> translated 0.9-1.5 s this session vs ~0.8 s before), and that variance dominates the end-to-end numbers. Credits ~ +3.7 for probes and the two benchmarks (estimate now 90.02).

### Latency round 2: every number (2026-12-25)
Raw files: runs/latency-r2/bench-vad.json, runs/latency-r2/bench-manual.json (gitignored).

**STT probe, hi_00 alone (speech stops at 5.04 s, clip ends 6.64 s; 14 partials in every mode)**

| Mode | End signal sent | vad.speech_end | transcript.final | Final after speech stops |
|---|---|---|---|---|
| VAD, silence 400 ms | (clip's own silence) | 5.66 s | 5.89 s | +0.85 s |
| Manual, speech_end | 6.64 s | — | 6.94 s | +0.30 s after signal |
| Manual, flush | 6.64 s | — | 6.84 s | +0.20 s after signal |

**Bulbul v3 time to first audio (pace 1.15, min_buffer_size 30, one sentence ~100 chars)**

| Lang | max_chunk_length | First audio | Last chunk | Chunks |
|---|---|---|---|---|
| hi | 150 | 0.34 s | 1.15 s | 15 |
| hi | 50 | 0.36 s | 1.30 s | 17 |
| en | 150 | 0.34 s | 1.11 s | 14 |
| en | 50 | 0.35 s | 0.96 s | 12 |

**End-to-end benchmark (bench_ws, cache off), seconds after the speaker stopped**

| Clip | Speech length | Mode | Final | Translated | First voice | Voice ends |
|---|---|---|---|---|---|---|
| hi_00 hi→bn | 4.08 | VAD | +0.59 | +2.03 | +2.31 | +7.94 |
| hi_00 hi→bn | 4.08 | Manual | +0.58 | +1.94 | +2.35 | +7.90 |
| bn_02 bn→hi | 3.68 | VAD | +0.56 | +2.01 | +2.35 | +5.74 |
| bn_02 bn→hi | 3.68 | Manual | +0.62 | +1.95 | +2.30 | +5.78 |
| en_00 en→bn (1st sentence) | 4.24 | VAD | −1.53 | −0.83 | −0.55 | — |
| en_00 en→bn (1st sentence) | 4.24 | Manual | −1.62 | −0.93 | −0.65 | — |
| en_00 en→bn (2nd sentence) | 4.24 | VAD | +0.44 | +1.30 | — | +4.31 |
| en_00 en→bn (2nd sentence) | 4.24 | Manual | +0.40 | +1.01 | — | +5.21 |
| bn_03 bn→en | 2.56 | VAD | +0.54 | +1.42 | +1.77 | +4.17 |
| bn_03 bn→en | 2.56 | Manual | +0.62 | +1.47 | +1.89 | +4.31 |

Translate time (final → translated) in these runs: hi_00 1.44 / 1.36, bn_02 1.45 / 1.33, en_00 0.86 / 0.61, bn_03 0.88 / 0.85 s (VAD / manual).

Previous reference run (verb-final cuts, before this round), first voice: hi_00 +2.05, en_00 −0.72, bn_02 +2.13, bn_03 +1.63; voice ends 7.64 / 4.76 / 5.41 / 4.16.

**Phrase cache, "ठीक है" (hi, male voice, 0.35 s of audio):** first call 534 ms to first audio (includes opening the socket), second call 0 ms.

**Browser voice jitter buffer:** 0.05 → 0.02 s.

**Credits:** 86.33 → 90.02 estimated (+3.69).

## 2026-12-25 — No public deployment
Hackathon rules give a 100% penalty for public deployment. Dropped the deploy idea. Judges see it through a demo video and a one-command local run instead.

## 2026-12-25 — Judge-score push: interface languages, speaker cue, one-command run, README, demo script

Self-review as a judge scored Setu 65/100 (demo 7/10, innovation 19/30, usability 17/30, real-life 22/30). Public deployment is ruled out (100% penalty). Built:

**Speaker cue (the USP made visible).** Setu translates while it keeps listening, so the speaker never waits. The server now tells the speaker where their words are: `relay {translating, hearing, ms}`.
- `translating`: pieces still being translated (counted in `_enqueue`, done in the commit worker; revisions not counted).
- `hearing`: translated voice streaming to the listener; `ms` = audio left on their side (bytes / 48000).
- Both can hold at once. The pill reads e.g. "You are speaking · Dida is hearing you, translating the rest" and never asks the speaker to pause (first draft said "wait a moment"; wrong for a simultaneous system, removed).
- First version flickered: "hearing" dropped to 0 between audio chunks. Fixed with an explicit voicing flag.
- Live check, en_00 (real Sarvam, 1 clip): sentence 1 translated at −1.65 s while the speaker was still talking; at +0.42 s sentence 2 was translating while the listener still had 1.04 s of sentence 1's voice left.
- Mock test asserts translating and hearing both occur and both clear at the end.

**Interface in Hindi and Bengali.** `web/src/lib/i18n.ts`. The lobby switches language as you pick it; the call screen, captions, controls and end screen follow your call language. Browser check (Playwright, mock): Hindi lobby, Bengali call, English phone layout; no errors.

**Cut model shipped in the repo.** `runs/` is gitignored, so a clone had no GRU and silently fell back to the hand rules. Weights copied to `models/laal.npz` (30 MB, tracked); a missing file now logs a warning; `/health` reports `cut_model`. Verified from a copy without `runs/`. Speed: 0.99 ms median, 1.95 ms p95 per partial on CPU (570 calls).

**One-command run.** `./run.sh` (demo mode, free) and `./run.sh --real`. Checks tools and busy ports, installs, starts both, fails loudly if either dies, stops its whole process group on exit. Tested from a clean copy with a fresh npm install: pages 200, health ok, two-person browser call works. Bugs found while testing: it reported "running" when the web app had failed; `uv run` left uvicorn behind on exit. Both fixed.

**README** rewritten to lead with simultaneous translation: diagram, the cut-model table, the end-to-end latency table, Sarvam products used. **docs/DEMO.md**: 2:30 video script and a consent guide for recording a real grandparent call (only the user can record these).

Credits this step: ~0.35 (one en_00 benchmark run).

## 2026-12-25 — README restructured
README rewritten in the user-supplied template style (centered header, collapsible contents, highlights, getting started with configuration and service tables, features, usage with real clip outputs and screenshots, how it works, Sarvam APIs, project structure, testing with all measured results, troubleshooting, references). New images in docs/images (logo.svg from the app's bridge mark, landing, Hindi join screen, Bengali call screen with the speaker cue). Every example is a logged real output; mermaid diagrams render.

## 2026-12-25 — 8 more languages (11 in all)

Added Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi and Odia (leaderboard: 2 points per Indian language).
- **Backend:** `sarvam.LANGS` holds all 11. Odia is `od-IN` for Translate and Bulbul but `or-IN` for realtime STT (`STT_LANGS`).
- **Cut policy:** `CUT_LANGS = hi, bn, en`. For any other source or target, `Committer.feed` returns nothing, so the whole sentence is translated at its end. No KeyError path into the hand rules.
- **Guard:** the kin/name check skips languages without word lists. Indian grouping now runs for every Indian target, with rupee words for all 11 (a Tamil output had "ரூ.12000").
- **Web:** 11 languages in the pickers. The interface falls back to English for the 8 new ones (their calls, captions and voice are in their own language). Noto Sans for 7 more scripts, loaded on demand.
- **Bugs found:**
  - `next/font` rejects spread options (every page 500'd); tsc missed it, the browser check caught it.
  - Malayalam overflowed a 4-column picker; went back to 3 columns.
- **Test clips:** `spike/lang_clips.py`. One English family sentence, translated by sarvam-translate, voiced by Bulbul (shubh), with silence padding. Marked "Generated voice" in the app.
  - Sarvam Translate rendered "Grandma" as grandfather in Gujarati (દાદા) and Malayalam (മുത്തച്ഛാ). Left as is: these are just the spoken test sentences.

**Live, one call each (bench_ws, cache off), heard in English; seconds after the speaker stopped:**

| Clip | Final (last) | Translated | First voice | Voice ends |
|---|---|---|---|---|
| ta_00 | +0.50 | +1.27 | −4.04 | +3.29 |
| te_00 | +0.47 | +1.23 | −4.57 | +2.83 |
| mr_00 | +0.77 | +1.49 | −2.91 | +4.87 |
| gu_00 | +0.55 | +1.33 | +1.66 | +4.96 |
| kn_00 | +0.49 | +1.15 | −3.63 | +2.77 |
| ml_00 | +0.68 | +1.40 | −3.74 | +4.50 |
| pa_00 | +0.64 | +1.46 | +1.76 | +5.26 |
| od_00 | +0.34 | +0.99 | −1.16 | +2.55 |
| hi_00 → ta | +0.67 | +2.11 | +2.46 | +7.70 |

- All translations correct.
- Early voice here comes from Saaras ending sentences at the clips' comma pauses. It is not the cut model (which is off for these languages). Generated speech pauses cleanly; real speakers may pause less.

Raw: runs/latency-r2/bench-langs.json. Credits ~93.6 before the clips; see /health for after.

## 2026-12-25 — More Sarvam products (submission form asks which ones)

The form lists 11 products. The leaderboard gives 10 each for the first 3 and 5 for each after. I checked each one's docs (a subagent read docs.sarvam.ai) and made one tiny real call to every API we adopted.

| Product | Decision | Why / how |
|---|---|---|
| Sarvam 105B, Saaras, Bulbul, Mayura/Sarvam Translate | already used | — |
| Token Factory | already used | It is the chat-completions platform the summaries call (/v1/chat/completions, sarvam-105b) |
| Sarvam Prism | added | After each call, one Decisions call. Choice: well / okay / worried. A sample "knee pain, can't sleep" call came back worried, p = 0.75. Kept only when confidence ≥ 0.5, shown on the call page |
| Document AI | added | "Share a photo" in a call. Parse job (sarvam-vision-v1), polled; the result arrives gzipped *without* a Content-Encoding header, so it is unpacked by hand. Blocks are joined in reading order, translated by the normal guarded path, sent as a caption tagged Photo, and kept in the transcript, so the summary sees it. Live test: an English prescription reached the Bengali listener in 4.3 s; Metformin 500 mg, the times and the drop count all survived |
| Dictate | added | Mic button on the plan form, recording up to 25 s (MediaRecorder webm/opus; Dictate accepts webm, tested). The Hindi clip came back exact, with "12,000" written as a number |
| Content Studio | no | User: too expensive (₹40 per minute of dubbing) |
| Voice Agents (Samvaad) | not done | Agents are built in the Indus app; WhatsApp/text agents are enterprise-only |
| Cowork | not possible | "Not generally available yet", contact sales |

- **Dependency avoided:** python-multipart is not installed, so the two upload routes take the raw file as the request body, with options in the query string.
- **Prices unknown:** Prism and Document AI prices weren't published where we looked. The ledger guesses Rs 10 per 1M Prism tokens and Rs 1.5 per page; check the dashboard.
- **Bug caught live:** I inserted the new functions between `@asynccontextmanager` and `stt_stream`, so the decorator wrapped `decide` and live speech died ("'async_generator' object has no attribute…"). Mock tests can't see it (they never open the real speech socket). A browser check showed the notice. Fixed, and confirmed with one real hi_00 run (voice +1.26 s).

## One cut model for all 11 languages (2026-12-25)

**Labels:** `spike/laal/multi.py` translated the sentence set into the 8 new languages, then every sentence into every other language with IndicTrans2 (about 142k translations, 81 min on the RTX 3050). mBERT alignment then marked where each sentence can be cut safely (Odia transliterated to Devanagari for alignment only). Result: 131,229 rows over 104 new directions, plus the 6 old ones. A sentence and all its translations share one split.

**Training:** `train.py --multi --kinds gru --ahead 0 --tag multi`, default size (dim 64, hidden 128, 2^17 buckets, 8.5M params). Dev AUC peaked at epoch 2 (0.743) and then fell while training loss kept dropping, so the model overfits early. A larger model is unlikely to help; skipped.
- Overall test: AUC 0.749, F1/P/R at 0.5 = 0.693 / 0.684 / 0.702 (old 3-language gru_a0: AUC 0.746).

**The 6 live directions, same test sentences, threshold 0.6 (F1 / precision / recall):**

| Direction | Old gru_a0 | New multi | AUC old → new |
|---|---|---|---|
| hi>bn | 0.761 / 0.797 / 0.727 | 0.783 / 0.794 / 0.773 | 0.692 → 0.691 |
| hi>en | 0.566 / 0.810 / 0.435 | 0.634 / 0.798 / 0.525 | 0.756 → 0.743 |
| bn>hi | 0.747 / 0.784 / 0.713 | 0.810 / 0.762 / 0.864 | 0.661 → 0.688 |
| bn>en | 0.498 / 0.795 / 0.363 | 0.567 / 0.730 / 0.464 | 0.723 → 0.696 |
| en>hi | 0.573 / 0.761 / 0.460 | 0.563 / 0.778 / 0.441 | 0.761 → 0.759 |
| en>bn | 0.521 / 0.723 / 0.407 | 0.563 / 0.737 / 0.456 | 0.719 → 0.726 |

The old model may have trained on some of these sentences (it used a different split), so the comparison favours it. The new one cuts more often at about the same precision; bn>en loses some precision (0.795 → 0.730).

**Which directions get early cuts (decision):**
- First try: precision at 0.6 at least 0.723 (the old model's lowest) and recall at least 0.05. That gave 42 directions. Rejected: close-order pairs like pa>hi have ~85% safe cuts, so a model that cuts after almost every word still scores high precision. In a test, pa>hi split "ਗਿਆ ਸੀ" into scraps.
- Chosen: also require AUC at least 0.68 (the new model's lowest on the old 6), so the model must actually tell good cuts from bad ones. **18 directions:** bn>en bn>hi en>bn en>hi gu>en gu>kn hi>bn hi>en hi>kn hi>ta kn>en kn>hi kn>pa mr>en pa>bn pa>en ta>en te>en. The other 92 stay whole-sentence. List in `runs/laal/pairs_multi.txt`.
- Not covered: od>en (AUC 0.62), ml>en; en>indic for the new languages (low recall).

**Export:** `models/laal.npz` 15.8 MB (was 31.4 MB; float16 embeddings), numpy vs torch max difference 1.2e-4. Mock tests pass. Hand checks: hi>en cuts at "बंद करवा दिया" (as before); pa>en cuts at "ਮੈਂ ਕੱਲ੍ਹ ਬਾਜ਼ਾਰ ਗਿਆ ਸੀ"; pa>hi stays whole.

**Live (bench_ws, cache off), seconds after the speaker stopped:**

| Clip | Translated | First voice | Voice ends | Earlier today (whole sentence) |
|---|---|---|---|---|
| ta_00 → en | +1.16 | −4.01 | +2.70 | +1.27 / −4.04 / +3.29 |
| hi_00 → ta | +1.89 | +2.22 | +6.56 | +2.11 / +2.46 / +7.70 |

No early cut fired in either clip: Saaras sent each sentence as one final, so the gains are run-to-run noise, not the model. The new directions are checked offline only.

## Public deploy and demo video (2026-12-25)

- **Rule change (user):** the 100% penalty for public deployment is gone. "Shipped" (50 pts) needs a README with setup steps plus a working link or demo video.
- **Deploy (decision: OCI free ARM VM, nginx + Docker, user's choice):** `deploy/compose.yml` runs api (uvicorn), web (`next start`) and nginx (Let's Encrypt via certbot, websocket upgrade for `/ws/`). `deploy/up.sh` gets the first certificate. The web app calls the API on its own origin (`NEXT_PUBLIC_SETU_API=same-origin`).
- **Credit cap for a public link (decision: 25 credits):** `SETU_BUDGET_LEDGER=1` makes the server count its ledger at start, so restarts don't reset the cap. Tested: 23.5 spent, a 2-credit call refused. When the cap is hit, calls stop translating (no free fallback).
- **Demo video:** `docs/setu-demo.mp4`, 27 s. A real call recorded with Playwright (new headless Chrome, so audio plays) into a private PulseAudio sink: Dadu plays hi_01 and hi_02, Arjun hears Bengali. The self-correction "5 बजे, नहीं नहीं, 6 बजे" became 6টায় ("used the corrected number"), "ढाई लाख" stayed আড়াই লক্ষ, and the first piece "ডাক্তার বলেছেন …" was spoken 0.2 s early. About 2 credits for two recordings.
- Not built locally: the Docker images (disk had 300 MB free). First build happens on the VM.

**Live deploy (2026-12-25):** https://129-154-33-115.sslip.io on an OCI free VM.Standard.E2.1.Micro (1 GB, Hyderabad; the user's choice over the ARM VM).
- dnf could not install Docker on 1 GB (slow, then the VM stopped answering SSH; rebooted). Used Docker 29.10.2 static binaries with a systemd unit, plus 4 GB swap, and disabled dnf-makecache.timer. No git on the server: `git archive HEAD deploy` is copied over SSH, `.env` copied with mode 600.
- Images built by GitHub Actions (amd64) and pulled from GHCR (public). First CI build failed: `/calls/[id]` read `params` outside `<Suspense>`, which a production build refuses (only `next dev` had run before). Fixed and checked with a local `next build`.
- Let's Encrypt failed once (OCI security list had 80/443 closed), worked after the user opened them. Registered without an email (EMAIL now optional in up.sh). Certificate valid to 2027-03-25, renewed by the certbot container.
- Real call through the public site, hi_00 → bn: final +0.52 s, Bengali text +2.21 s, voice +2.45 s, voice ends +7.73 s (LAN laptop: text about +1.3 s). The small VM adds about 1 s. 0.51 credits.

## 2026-12-26 — Early cuts on real speech: a Bengali bug, and a wrong claim corrected

**Correction.** The 2026-12-25 bench said "Saaras sent each sentence as one final" when no early cut fired. Wrong: the recorded streams have a partial about every 0.3 s that keeps up with the speech. The model and its gates decide. Replaying the 12 real streams (`runs/latency-20261224-201601.json`) through the shipped Committer shows hi_00 > ta and > bn don't cut because the model isn't confident there; hi_00 > en cuts 1.26 s early.

**Bug:** no Bengali source ever cut. `norm()` drops the Bengali nukta from the word but the verb-suffix list wasn't normalised, so "খায়নি" never matched "য়নি", and the verb-end gate blocked the cut. Fixed in `policy._verb_end` (suffixes normalised like the word lists).
- bn_03 > hi now sends "বাবা আজ ওষুধ খায়নি" 0.74 s before the speaker stops.
- bn_01 (self-corrected amount) still waits for the end. Right call.
- Real streams, hi/bn/en: **11 of 24 directions** send a piece before the speaker stops (10 before the fix).

**Test:** `tests/test_cuts_real.py` + `tests/fixtures/real_partials.json` (14 KB, the 12 partial streams). Fails without the fix, passes with it. Mock room, numbers and accounts tests still pass.

**Not done:** future first-person Bengali verbs ("পৌঁছব") still don't count as verb ends; adding a bare "ব" suffix would also match nouns like "জবাব". Credits: 0.
