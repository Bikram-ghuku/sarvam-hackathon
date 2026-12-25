# Demo video (2:30) and the real family call

## Before recording

- Run with real speech: `./run.sh --real` (or the LAN setup for a phone). Check `/health` says `"cut_model": true`.
- Two devices side by side in frame, or one screen split into two browser windows (one private).
  Left: the grandparent's side in Bengali or Hindi. Right: the grandchild's side in English.
- Headphones on at least one side, so the translated voice isn't picked up again as speech.
- Screen recorder with **system audio on** (OBS: Desktop Audio + Mic). Judges must *hear* the
  translated voice start while the speaker is still talking.
- Budget: a 2-minute take is about 3–5 credits. Do one dry run first.

## Script

| Time | On screen | Say (voice-over or caption) |
|---|---|---|
| 0:00–0:15 | Landing page, then a photo or clip of a grandparent on a phone | "My grandmother speaks only Bengali. Her grandson in Pune speaks English. They call less because they can't really talk. Setu fixes that." |
| 0:15–0:30 | Grandchild starts a call from the dashboard, copies the link; grandparent opens it and the join screen is in Bengali | "She joins from a link, and the screen is in Bengali. She picks 'woman', so her translated voice is a woman's (and into Hindi, the verbs agree: मैं आऊँगी, not आऊँगा)." |
| 0:30–1:05 | **The key shot.** Grandchild says two sentences without stopping: "Dida, I booked your train tickets for Tuesday. The train leaves at seven fifteen in the morning." Point at the right moment: the Bengali voice starts on the left while he is still talking. His pill says "You are speaking · Dida is hearing you, translating the rest". | "Setu doesn't wait for you to stop. A small model we trained predicts where a sentence can safely be cut, and starts translating that piece while it keeps listening." |
| 1:05–1:30 | Point back at the Bengali side: the time was spoken as সোয়া সাতটায়. Then the grandparent answers in Bengali with a self-correction: "বাড়ির কাজে দেড় লাখ টাকা লাগবে। না না, দুই লাখ।" | "She heard 'seven fifteen' the way she'd say it: সোয়া সাতটা. Then she corrected herself, and Setu kept only the corrected amount, in the caption and in the call record." |
| 1:30–1:50 | Hindi sentence with the verb at the end; show the caption land whole | "Hindi and Bengali put the verb last. Cutting early there gives wrong translations, so the model only cuts after a verb. We measured that trade on real recordings." |
| 1:50–2:10 | Latency section of the landing page, then the chrF table from the README | "Measured end to end over our own WebSockets: English voice starts half a second before the speaker stops; Bengali about 1.8 seconds after." |
| 2:10–2:30 | Dashboard: the call summary, and who is due a call next | "After the call, a short summary, and a nudge when it's been too long. Setu: so families call more." |

Tips:
- Keep the cursor still in the key shot; zoom in on the two captions and the pill in editing.
- Show the timer overlay (`voice x.x s` in the top bar) once, not throughout.
- If a translation comes out wrong on a take, use another take. Don't edit the text.

## Recording a call with a real grandparent

One real call is worth more to judges than any feature. Do it right:

1. **Ask first, on camera or in writing.** Tell them what it is, that it will be shown to hackathon
   judges, and that they can say no or stop at any time. Keep the yes (a short voice note is fine).
2. **Their words, their choice.** Let them talk about anything ordinary (food, health, a festival).
   Don't script them, and avoid private details: addresses, account numbers, medical specifics.
3. **Record only the screen and the call audio**, not their face unless they are happy with it.
4. **Afterwards**, play them the clip and ask if it's OK to use. Delete it if not.
5. In the pitch, show 20–30 seconds and one line of what they said about it, quoted exactly.

Call records stay on the machine running Setu (SQLite, `data/`); nothing is published.
