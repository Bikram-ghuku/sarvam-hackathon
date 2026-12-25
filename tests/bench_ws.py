"""End-to-end latency benchmark, audio in and audio out over Setu's WebSockets.

Two clients join a real call on a running server. A streams a recorded clip in real time, 80 ms
frames with the browser's voice-gate logic (speech_pause at 240 ms of quiet, speech_end at 400 ms).
B listens and times every caption and translated-voice frame, and saves the voice it received as
a WAV so it can be checked by ear. Times are relative to when A stopped speaking.

Uses real Sarvam credits (~1 per clip). Start the server with SETU_NO_CACHE=1 for honest numbers.
    uv run python tests/bench_ws.py [out.json] [clip ...]      # e.g. hi_00 bn_03
Env: SETU_BENCH_HOST (default 10.124.0.108:8000), SETU_BENCH_OUT (default data/bench)."""
import asyncio, json, ssl, sys, time, wave
import httpx, numpy as np, websockets

import os
BASE = os.environ.get("SETU_BENCH_HOST", "10.124.0.108:8000")
OUT = os.environ.get("SETU_BENCH_OUT", "data/bench")
GENDER = os.environ.get("SETU_BENCH_GENDER", "m")   # the test clips are read by a male voice   # received voice, one WAV per clip
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

async def run(clip, src, tgt):
    code = httpx.post(f"https://{BASE}/api/rooms", verify=False).json()["code"]
    w = wave.open(f"data/clips/{clip.split(':')[0]}.wav"); x = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    frames = [x[i:i + 1920] for i in range(0, len(x) - 1919, 1920)]
    rms = [float(np.sqrt(((f / 32768) ** 2).mean())) for f in frames]
    loud = [k for k, r in enumerate(rms) if r > 0.012]
    s_start, s_end = loud[0] * .08, (loud[-1] + 1) * .08
    ev, pcm = [], []
    lst = await websockets.connect(f"wss://{BASE}/ws/rooms/{code}?name=B&lang={tgt}&voice=1", ssl=CTX, max_size=None)
    spk = await websockets.connect(f"wss://{BASE}/ws/rooms/{code}?name=A&lang={src}&voice=0&gender={GENDER}", ssl=CTX, max_size=None)
    await asyncio.sleep(1.0)
    t0 = None
    async def listen():
      try:
        async for m in lst:
            t = time.monotonic() - t0 if t0 else None
            if t is None: continue
            if isinstance(m, bytes):
                if m[0] == 3: ev.append((t, "voice", len(m) - 2)); pcm.append(m[2:])
            else:
                d = json.loads(m)
                if d["type"] == "caption":
                    ev.append((t, d["stage"] + ("-rev" if d.get("revised") else "") + ("-done" if d.get("complete") else ""),
                               d.get("text") or d.get("original")))
      except BaseException as e:
        print(f"  !! listener stopped: {type(e).__name__} {e} close={lst.close_code}")
        raise
    async def drain():                   # A's own cue: where A's words are for B
        async for m in spk:
            if not isinstance(m, bytes) and t0:
                d = json.loads(m)
                if d["type"] == "relay":
                    ev.append((time.monotonic() - t0, "relay", f"translating={d['translating']} hearing={d['hearing']} ms={d['ms']}"))
    lt, dt = asyncio.create_task(listen()), asyncio.create_task(drain())
    floor, open_, quiet, pre, paused = 0.004, False, 0, [], False
    t0 = time.monotonic()
    for k, f in enumerate(frames):
        r = rms[k]
        if not open_: floor = floor * .95 + min(r, .05) * .05
        msg = b"\x01" + f.tobytes()
        if r > max(0.012, floor * 3):
            quiet = 0
            if paused:
                paused = False; await spk.send(json.dumps({"type": "speech_resume"}))
            if not open_:
                open_ = True; [await spk.send(p) for p in pre]; pre = []
            await spk.send(msg)
        elif open_:
            quiet += 1
            if quiet == 3:
                paused = True; await spk.send(json.dumps({"type": "speech_pause"}))
            await spk.send(msg)
            if quiet >= 5:
                paused = False
                open_ = False; quiet = 0; await spk.send(json.dumps({"type": "speech_end"}))
        else:
            pre = (pre + [msg])[-4:]
        await asyncio.sleep(max(0, t0 + (k + 1) * .08 - time.monotonic()))
    await asyncio.sleep(9)
    lt.cancel(); dt.cancel(); await spk.close(); await lst.close()
    # playback: chunks play back to back at 24 kHz s16
    play_end, first_voice = 0.0, None
    for t, kind, n in ev:
        if kind == "voice":
            first_voice = first_voice or t
            play_end = max(play_end, t) + n / 48000
    import os; os.makedirs(OUT, exist_ok=True)
    with wave.open(f"{OUT}/{clip.split(':')[0]}_{src}-{tgt}.wav", "wb") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(24000); o.writeframes(b"".join(pcm))
    rel = lambda t: f"{t - s_end:+.2f}s"
    print(f"\n== {clip} {src}->{tgt}  speech {s_start:.2f}-{s_end:.2f}s ({s_end - s_start:.1f}s long)")
    seen = set()
    for t, kind, txt in ev:
        if kind == "voice" or (kind == "partial"): continue
        key = (kind, txt)
        if key in seen: continue
        seen.add(key)
        print(f"  {rel(t):>7}  {kind:22} {str(txt).replace(chr(10), ' / ')[:110]}")
    if first_voice:
        print(f"  {rel(first_voice):>7}  first translated voice audio")
        print(f"  {rel(play_end):>7}  translated voice finishes playing")
    return {"clip": clip, "first_voice": first_voice and first_voice - s_end, "voice_done": play_end - s_end,
            "first_text": next((t - s_end for t, k, _ in ev if k.startswith("translated")), None),
            "speech_s": s_end - s_start}

async def main():
    out = []
    runs = [("hi_00", "hi", "bn"), ("bn_02", "bn", "hi"), ("en_00", "en", "bn"), ("bn_03", "bn", "en"),
            # self-corrections and a contrast, run by name: hi_01 bn_01 en_01
            ("hi_01", "hi", "en"), ("bn_01", "bn", "hi"), ("en_01", "en", "hi"),
            # the other 8 languages (generated clips, spike/lang_clips.py), heard in English,
            # and Hindi heard in Tamil: run by name, e.g. ta_00 te_00 … hi_00:ta
            *[(f"{l}_00", l, "en") for l in ("ta", "te", "mr", "gu", "kn", "ml", "pa", "od")],
            ("hi_00:ta", "hi", "ta")]
    default = {"hi_00", "bn_02", "en_00", "bn_03"}
    only = sys.argv[2:]
    for clip, src, tgt in [r for r in runs if (r[0] in only if only else r[0] in default)]:
        out.append(await run(clip, src, tgt))
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else f"{OUT}/bench.json", "w"), indent=1)
asyncio.run(main())
