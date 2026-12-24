# Setu architecture

Setu is a one-to-one browser voice call, carried entirely over WebSockets. There is no video: each person is shown as a live orb that moves with their voice. Each person speaks Hindi, Bengali or English and
reads (and optionally hears) the other person in their own language.

## One connection per person

Everything in a call goes over one WebSocket per person to our server. There is no WebRTC,
so no STUN or TURN servers and no NAT traversal: if a browser can load the page, it can join the
call. The trade is that all media passes through our server.

Each browser sends, as binary messages:
- `[1]` + 80 ms of its own mic: 24 kHz mono s16le (3,840 bytes), the Inter-IIT format.
  A browser-side voice gate sends only frames with speech, so silence costs no bandwidth and no
  Sarvam credits. **The same frames are the call audio and the speech-to-text input.**

The server sends back `[kind][speaker slot]` + payload:
- `[1]` call audio: the speaker's frames resampled to 16 kHz and mu-law encoded (128 kbps while talking)
- `[3]` translated voice from Sarvam TTS, s16le 24 kHz

```
 browser A ──ws── FastAPI room hub ──ws── browser B, C
   mic frames ──►  ├─ relay: call audio (mu-law) to the other person, if same language
                 └─ per speaker: Sarvam realtime STT (saaras:v4, 16 kHz)
                          │ final utterance
                          ▼
              translate ONCE per listener language (not per listener)
              hi/bn: sarvam-translate:v1   en: mayura:v1
                          ▼
              captions to the listener · TTS (bulbul:v3) if they have voice on
```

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
| Fan-out | Work is per *language*, not per listener: 3 listeners on 2 languages = 2 translations. |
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

## Latency budget (from the day-1 spike, medians)

| Stage | Now |
|---|---|
| STT: final transcript after speech ends | 0.96 s (VAD silence 600 ms → 400 ms in the app) |
| Translate | 0.68–1.30 s depending on pair |
| TTS first audio | 0.28 s |
| Speaker stops → translated voice | 2.08 s median, before clause-by-clause commits |

Live captions in the speaker's own language appear about 0.5 s after speech starts.
