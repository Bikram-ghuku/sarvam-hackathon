# Setu architecture

Setu is a one-to-one browser voice call, carried entirely over WebSockets. There is no video: each person is shown as a live orb that moves with their voice. Each person speaks Hindi, Bengali or English and
reads (and optionally hears) the other person in their own language.

## One connection per person

Everything in a call goes over one WebSocket per person to our server. There is no WebRTC,
so no STUN or TURN servers and no NAT traversal: if a browser can load the page, it can join the
call. The trade is that all media passes through our server.

Each browser sends, as binary messages:
- `[1]` + 80 ms of its own mic: 24 kHz mono s16le (3,840 bytes).
  A browser-side voice gate sends only frames with speech, so silence costs no bandwidth and no
  Sarvam credits. **The same frames are the call audio and the speech-to-text input.**

The server sends back `[kind][speaker slot]` + payload:
- `[1]` call audio: the speaker's frames resampled to 16 kHz and mu-law encoded (128 kbps while talking)
- `[3]` translated voice from Sarvam TTS, s16le 24 kHz

Control messages are JSON on the same socket: `speech_pause` / `speech_resume` / `speech_end`
from the browser's voice gate; `caption`, `voice_start` and `relay` from the server.

```mermaid
flowchart TB
  subgraph A["Browser A (speaker)"]
    direction LR
    MIC["Mic<br/>80 ms frames"] --> GATE["Voice gate<br/>pause 240 ms · end 400 ms"]
    PILL["Status pill: 'Dida is hearing you,<br/>translating the rest'"]
  end

  subgraph S["Setu server: one asyncio process, CPU only"]
    direction LR
    STT["Saaras v4<br/>streaming STT"] -- partial words --> CUT["GRU cut model<br/>+ veto rules"]
    CUT -- piece --> TR["Translate each piece<br/>in parallel, with deadlines"]
    TR --> ORD["Commit in order<br/>+ whole-sentence revision"]
    STT -- final --> ORD
    ORD --> GUARD["Guards: numbers, times,<br/>self-corrections"] --> TTS["Bulbul v3<br/>streaming voice"]
    RELAY["Relay raw call audio<br/>(same language only)"]
  end

  subgraph B["Browser B (listener)"]
    direction LR
    CAP["Captions in B's language"]
    SPK["Translated voice"]
  end

  GATE -- "WebSocket: [1] PCM" --> STT
  GATE -.-> RELAY
  ORD -- caption --> CAP
  TTS -- "[3] 24 kHz PCM" --> SPK
  RELAY -. "[1] mu-law" .-> SPK
  S -. "relay: translating / hearing" .-> PILL
```

Into Hindi and Bengali we use `sarvam-translate:v1` (fully native script for elders); into
English, `mayura:v1`. The call summary afterwards is one `sarvam-105b` call with reasoning off.

## Translating while still listening

The speaker never waits. Speech-to-text streams partial words; the GRU cut model reads them and,
as soon as the words so far can be translated on their own, sends that piece to be translated and
spoken. STT keeps running the whole time, so the next piece is being heard while the previous one
is translated or already playing. The commit worker awaits pieces in order, so they are always
spoken in order, and a piece that misses its deadline (2.5 s early, 6 s for the last) is dropped
rather than stalling the call; the whole-sentence revision covers it.

```mermaid
sequenceDiagram
  autonumber
  participant A as Speaker (English)
  participant STT as Saaras STT
  participant G as GRU cut model
  participant T as Translate
  participant V as Bulbul voice
  participant B as Listener (Bengali)

  A->>STT: "Mom, I booked your tickets for the 23rd."
  STT->>G: partial words
  G->>T: piece 1 (GRU cut or sentence end)
  Note over A,STT: keeps talking: "The train leaves at seven fifteen…"
  T->>V: মা, আমি তোমার 23 তারিখের টিকিট বুক করেছি
  V->>B: voice starts 0.55 s before A stops
  V-->>A: relay: hearing
  STT->>G: more partial words, final transcript
  G->>T: rest of the sentence
  T-->>A: relay: translating (while B still hears piece 1)
  T->>V: ট্রেনটি সকাল 7:15-এ ছাড়বে
  V->>B: ট্রেনটি সকাল সোয়া সাতটায় ছাড়বে (7:15 spoken the way elders say it)
```

### Where the cut model is allowed to cut

```mermaid
flowchart TD
  P["New partial transcript"] --> M{"GRU readiness ≥ 0.6<br/>at a stable word?"}
  M -- no --> W["Keep listening"]
  M -- yes --> N{"Piece ≥ 3 words, not inside<br/>a number?"}
  N -- no --> W
  N -- yes --> V1{"Ends on a no-end word?<br/>अपना · सिर्फ · নিজের · just"}
  V1 -- yes --> W
  V1 -- no --> V2{"Next word finishes the verb?<br/>बंद | करवा दिया"}
  V2 -- yes --> W
  V2 -- no --> V3{"Hindi or Bengali piece without<br/>a final verb or punctuation?"}
  V3 -- yes --> W
  V3 -- no --> C["Cut: translate this piece now"]
```

Hindi and Bengali put the verb last, so most of their sentences are sent whole; English often
starts speaking before the speaker has finished. The measured trade-off is in the README.

### Bandwidth (estimates)

| Stream | Per sender | One call, server egress |
|---|---|---|
| Call audio, while talking | ~384 kbps up (PCM), 128 kbps down (mu-law) | ~0.13 Mbps, same-language calls only |
| Translated voice | | ~0.38 Mbps while a line is read |

So a busy call costs well under **0.5 Mbps of server egress**; 100 concurrent calls ≈ 25–35 Mbps.
Video was tried as JPEG frames over the socket and removed: too slow to feel live.

### Staying live on weak networks

WebSocket is TCP, so a lost packet delays everything behind it. We keep the call live by dropping,
never queueing:
- **Browser:** frames are skipped while `bufferedAmount` > 256 KB (the uplink is backed up).
- **Server:** each listener has one outgoing queue. Call audio is dropped once it holds 160 messages;
  captions and control messages are never dropped.
- **Playback:** call audio plays with a 120 ms jitter buffer; once it falls 600 ms behind live, new
  audio is dropped until it catches up.
- **Echo:** the mic gate's threshold rises with whatever the speakers are playing, so others'
  voices coming out of a laptop speaker are not re-sent as yours. Headphones are best.

## Keeping load and cost under control

| Concern | Design |
|---|---|
| Media bandwidth | mu-law call audio, speech-only uplink; see the table above. |
| Fan-out | Work is per *language*, not per listener: calls are one-to-one, so one translation direction per speaker. |
| Upstream STT sockets | One per *active* speaker, opened on speech and closed after 20 s of silence. |
| Slow clients | Each client has a bounded send queue: call audio drops first; captions never. One slow phone never delays the others. |
| Abuse | Room codes are random; max 2 people per room; max rooms per process (`SETU_MAX_ROOMS`). |
| Credits | Every Sarvam call goes through `setu.sarvam`: estimated cost is logged to `runs/ledger.jsonl`, with a per-process cap (`SETU_BUDGET`) and a per-room cap (`SETU_ROOM_BUDGET`). Translation and TTS results are cached on disk. |
| Development | `SETU_MOCK=1` swaps in fake STT/translation/TTS, so the full UI and room flow run with zero credits. |

## Scaling out (beyond one process)

Rooms are independent. A room is pinned to one backend process (sticky by room code at the load
balancer), so there is no cross-process state on the hot path; all of a call's media meets in that
one process. To run N processes, put a room
directory (room code -> process) in Redis and route `/ws/rooms/{code}` by it. The hub interface
(`setu.rooms.Hub`) is the only thing that changes. One asyncio process handles many rooms: relaying is
copying bytes, and the translation work is waiting on Sarvam. The per-frame CPU cost is one
24→16 kHz resample and a mu-law encode per speaker.

## Latency budget (measured 2026-12-25, end to end over Setu's WebSockets)

```mermaid
gantt
  title Bengali to English (bn_03), seconds after the speaker stops
  dateFormat x
  axisFormat %-S.%L s
  tickInterval 500millisecond
  section Speech-to-text
  Final transcript      :0, 540
  section Translate
  mayura                :540, 1420
  section Voice
  Bulbul first audio    :1420, 1770
  Voice plays           :1770, 4170
```

| Stage | Measured |
|---|---|
| Final transcript after the speaker stops | 0.44–0.59 s |
| Translate (per piece) | 0.6–1.5 s, varies run to run: the largest share |
| Bulbul first audio | 0.34 s |
| Cut model decision | ~1 ms per partial on CPU |
| Translated voice starts | −0.55 s (English) to +2.35 s (long Hindi/Bengali sentence) |

Short replies ("ठीक है", "okay") are served from a cache of translation and voice after the first time.
Live captions in the speaker's own language appear about 0.5 s after speech starts.
