"""One-to-one calls in mock rooms (no credits).
Hindi -> Bengali: the listener gets captions, early pieces and translated voice, none of the raw audio.
Hindi -> Hindi: the listener gets the raw audio and nothing is translated. A third person is refused."""
import asyncio, json, os, socket, subprocess, sys, time
import httpx, websockets

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

async def run(port):
    base = f"http://127.0.0.1:{port}"
    code = httpx.post(f"{base}/api/rooms").json()["code"]
    ws_url = f"ws://127.0.0.1:{port}/ws/rooms/{code}"
    same = f"ws://127.0.0.1:{port}/ws/rooms/" + httpx.post(f"{base}/api/rooms").json()["code"]
    async with websockets.connect(f"{ws_url}?name=Dida&lang=bn&voice=1") as dida, \
               websockets.connect(f"{ws_url}?name=Arjun&lang=hi&voice=1") as arjun, \
               websockets.connect(f"{same}?name=Maa&lang=hi&voice=1") as maa, \
               websockets.connect(f"{same}?name=Ravi&lang=hi&voice=1") as ravi:
        # a third person can't join a one-to-one call
        async with websockets.connect(f"{ws_url}?name=Third&lang=en&voice=1") as third:
            try:
                await asyncio.wait_for(third.recv(), 2)
                refused = False
            except websockets.ConnectionClosed as e:
                refused = e.rcvd.code == 4404
        raw_hi, translated_hi = 0, 0
        async def listen_hi():
            nonlocal raw_hi, translated_hi
            async for raw in maa:
                if isinstance(raw, bytes):
                    raw_hi += raw[0] == 1
                elif json.loads(raw).get("stage") == "translated":
                    translated_hi += 1
        got = {"partial": 0, "final": 0, "translated": None, "voice_start": None,
               "call_audio": 0, "voice": 0, "early": [], "revised": None, "final_at": None}
        async def listen():
            async for raw in dida:
                if isinstance(raw, bytes):
                    got[{1: "call_audio", 3: "voice"}[raw[0]]] += 1
                    continue
                m = json.loads(raw)
                if m["type"] == "caption":
                    if m["stage"] == "translated":
                        if m.get("revised"): got["revised"] = m
                        elif not m["complete"]: got["early"].append((m["text"], got["final_at"] is None))
                        else: got["translated"] = m
                    else:
                        got[m["stage"]] += 1
                        if m["stage"] == "final": got["final_at"] = time.monotonic()
                elif m["type"] == "voice_start":
                    got["voice_start"] = m
        relays = []
        async def listen_speaker():          # Arjun: where his words are for Dida
            async for raw in arjun:
                if not isinstance(raw, bytes):
                    m = json.loads(raw)
                    if m["type"] == "relay":
                        relays.append(m)
        t = asyncio.create_task(listen()); t2 = asyncio.create_task(listen_hi())
        t3 = asyncio.create_task(listen_speaker())
        frame = b"\x01" + (b"\x10\x00" * 1920)
        for i in range(40):                      # 3.2 s of "speech" at real time
            await arjun.send(frame)
            await ravi.send(frame)
            await asyncio.sleep(0.08)
        await arjun.send(json.dumps({"type": "speech_end"}))
        await ravi.send(json.dumps({"type": "speech_end"}))
        await asyncio.sleep(3)
        t.cancel(); t2.cancel(); t3.cancel()
    print(json.dumps({k: v for k, v in got.items()}, ensure_ascii=False, indent=1))
    assert got["partial"] > 3 and got["final"] == 1, got
    assert got["translated"] and got["translated"]["lang"] == "bn", got
    # pieces were translated while Arjun was still talking, before his final transcript
    assert got["early"] and got["early"][0][1], got["early"]
    assert got["revised"] and got["revised"]["text"], got
    assert got["voice_start"] and got["voice"] > 0, got
    assert got["call_audio"] == 0, got           # Bengali listener: translated voice only
    assert raw_hi >= 35 and translated_hi == 0, (raw_hi, translated_hi)   # same language: plain call
    assert refused, "a third person got into a one-to-one call"
    # the speaker is told his words are being translated, and that Dida hears them, while he goes on
    assert any(r["translating"] for r in relays), relays
    assert any(r["hearing"] for r in relays), relays
    assert not relays[-1]["translating"] and not relays[-1]["hearing"], relays[-1]   # all done
    print("same-language call: raw frames", raw_hi, "translations", translated_hi, "| third person refused")
    print("health:", httpx.get(f"{base}/health").json())

if __name__ == "__main__":
    port = free_port()
    env = {**os.environ, "SETU_MOCK": "1"}
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "setu.app:app", "--port", str(port)],
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for _ in range(50):
            try: httpx.get(f"http://127.0.0.1:{port}/health"); break
            except Exception: time.sleep(0.1)
        asyncio.run(run(port))
        print("PASS")
    finally:
        srv.terminate(); err = srv.communicate(timeout=5)[1].decode()
        if "Traceback" in err: print(err[-3000:])
