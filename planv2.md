# Setu v2: a hackathon-ready plan

## Scope: one-to-one calls only
- **Two people per call, at most.** Each speaker has exactly one listener language, so each line is one translation call and one voice stream (6 directions, one at a time).
- **Same language:** a plain call. Raw audio is relayed and nothing is translated.
- **Talking over each other:** if the listener starts speaking, their incoming translated voice ducks and is paused. Captions keep coming, and the voice resumes when they stop.
- **Interface:** two orbs facing each other, with translated words travelling across the bridge between them.

## The pitch
Family calls in any of 3 languages. Translation starts before you finish your sentence. Names, times and relatives come through exactly. The call remembers what your family said.

## 1. Translation pipeline: start before the sentence ends
- **No LLM prediction (dropped).** A guess costs about 1–2 s per call, and in that time the speaker has already said 3–5 more words, so it is stale on arrival.
- **Early pieces.** Commit and translate stable clauses while the person is still talking. Replaying the real clips, the rule-based version puts the first piece a median 1.4 s before speech ends. It's the baseline the learned model must beat.
- **Laal readiness model (GRU-CRF).** After each word of the live transcript, it outputs the chance that "this is enough to translate now". This is the meaning-unit idea from Zhang et al. (EMNLP 2020, ACL 2022), made small and streaming.
  - Labels (oracle): a cut after word i is correct when translating the prefix gives the start of the full-sentence translation unchanged.
  - Labels are made offline by a free local model on the RTX 3050 (IndicTrans2-distilled, MIT licence); no Sarvam credits.
  - Data: about 3k family-conversation sentences across hi, bn and en, written by sarvam-105b (about ₹10). They're rewritten to look like live transcripts: no punctuation, numbers as words, cut-off last words.
  - Model:
    - per-word inputs: character n-gram embeddings, language, our rule signals as features (verb ending, conjunction, number), and one word of lookahead from the unstable tail;
    - a one-way GRU, so it only reads the past, as streaming requires;
    - a CRF on top for coherent boundaries.
    - About 300k parameters, under 1 ms per word on CPU.
  - Hard rules stay as masks: never cut inside a number, time or amount.
  - The output score is the Laal meter on each speaker's orb. The commit threshold is tuned for LAAL vs chrF of the joined pieces against the full translation.
  - Evaluation: the rules vs GRU-CRF vs waiting for the end, on held-out real Sarvam transcripts (the 12 clips we have, plus 30 new ones).
- **Overlap everything.** Translate pieces in parallel but deliver them in order. Keep the voice socket warm with one queue per listener, so piece N is spoken while piece N+1 is being translated.
- **Fix the whole sentence after.** Once the sentence ends, retranslate it whole for the screen and the call memory. The early voice is already playing and stays as it is.
- **Family dictionary.** Each family's names, places and relatives are learned from past calls and fed into the names-and-numbers check. Dida stays Dida forever.
- **Tone carried across.** sarvam-105b tags each line as worried, excited or joking. That sets the Bulbul voice pace and pitch, so a worried question sounds worried. The tag runs alongside translation, never in front of it: if it's late, that piece uses the speaker's last tone.
- **A voice per person.** Each speaker gets their own Bulbul voice (age and gender picked at join), so you can tell who is talking with your eyes closed.
- **Hinglish and Banglish.** Mixed-language speech is handled as normal input: per-word language detection in the transcript, then the right model per piece.

### Fixes for the readiness model's known weaknesses
- **Cuts depend on the target language.** Condition the model on the call's one direction. Hindi→English needs later cuts than Hindi→Bengali.
- **Label with the translator we actually run.** Calibrate on about 300 sentences labelled with Sarvam itself (about ₹40). Use IndicTrans2 only for bulk pre-training.
- **Real speech, not just synthetic sentences.** Record about 20 minutes of real family-style speech (us plus one elder) through Sarvam STT, and train on the real stable-prefix streams.
- **Keep the voice consistent across pieces.** Carry the speaker's gender and the तुम/आप register across pieces, so the spoken voice never switches mid-sentence.
- **Prove it beats a baseline.** Ship the model only if it beats both the rules and a plain logistic regression on the same features, by more than the noise across clips.

### Better than cutting: retranslate, then speak what stays the same
Based on re-translation with target-side local agreement (Arivazhagan et al. 2020; Liu et al. 2020).
- **Retranslate the whole sentence so far.** On each trigger, Sarvam retranslates the full source prefix. At most one call per listener language is in flight; the latest wins.
- **Agree on the target side.** A target word is stable once two consecutive translations agree on it. Captions show stable words solid and the rest grey.
- **Speak only stable words.** They are streamed into one persistent Bulbul socket per listener language. Word order sorts itself out: English output won't stabilise until the Hindi verb arrives.
- **The model becomes a trigger.** The readiness model, or the rules, only decides when to call translation. A bad call wastes a few paise; it never puts a wrong word on screen or in the voice.
- **Cost.** About 3x the translation characters, at 2–3 words per call: roughly ₹0.4 per sentence per listener language, or about ₹20–40 for a 10-minute call. Cap it with the room budget, and fall back to pieces when the cap is close.

### If the readiness model loses
Keep the rules or a logistic-regression trigger: with retranslation, the trigger only affects cost, not correctness.

### Model choice
Fine-tune a small pretrained Indic encoder (IndicBERT v2 or MuRIL, causal-masked, about 10 ms per call) as the trigger rather than training a GRU-CRF from scratch. With about 3k sentences, pretraining matters more than the architecture.

## 2. System design: an event pipeline built to scale
- **Event stream.** Each stage is a worker on a stream, not one Python process: speech-to-text → commit → predict → translate → check → voice. Use NATS JetStream or Redis Streams, not Kafka: same partitioned, replayable design, about 50 MB of RAM instead of a JVM cluster. Say this to judges as a choice.
- **Partitioning.** Partition by room code, so one room stays in order while many rooms scale out. The WebSocket gateway stays thin and stateless.
- **Trace every sentence.** One trace per sentence (OpenTelemetry), covering every stage with timings. That feeds a live latency waterfall in the UI.
- **Replay.** Any recorded call can be re-run through a new pipeline version offline. That is how we show the scorecard improving between versions.
- **Overload.** When load is high, drop voice before captions and guesses before confirmed text. The budget is enforced per room and per family.
- **Load test.** 100 fake rooms in mock mode, showing p50/p95 per stage on a dashboard.

## 3. Interface
- **Bridge animation.** Words leave the speaker's orb, cross the screen and land in the listener's language as they are confirmed. You can watch translation happen.
- **Live vs final.** Pieces appear as the person speaks. When the whole-sentence revision lands, the line settles visibly.
- **Elder mode.** Huge captions, one big button, and automatic read-aloud; set by the grandchild with a link.
- **After the call.** A family memory card in each person's language: plans, dates, medicines, and "Dida's checkup Tuesday 6 pm", with a reminder.
- **Live ops page.** Latency waterfall, LAAL, guard fixes and credits spent, for the judges' demo.

## 4. Proof
- Scorecard: old flow vs early pieces, on 30+ clips with LAAL and accuracy.
- A real two-phone call with a Bengali or Hindi elder, recorded as the demo video.

## Order and cost
Day 1: finish early pieces and scorecard (in progress). Day 2: Laal GRU-CRF (data, oracle labels, training, A/B against the rules), warm voice sockets. Day 3: the event pipeline. Day 3: interface and memory. Day 4: load test, real call, video. Estimated about ₹300 of 1977 credits.
