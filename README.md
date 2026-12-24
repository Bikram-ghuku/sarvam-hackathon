# Setu

A browser voice call for families. Each person speaks Hindi, Bengali or English, and reads
(and can hear) the other person in their own language. Built on Sarvam AI for the Sarvam Year-End
Hackathon, Call Family More track.

## Run it

```
uv sync && (cd web && npm install)

# backend: SETU_MOCK=1 is free (fake speech); leave it out to use Sarvam (costs credits)
SETU_MOCK=1 uv run uvicorn setu.app:app --port 8000

# frontend
cd web && npm run dev          # http://localhost:3000
```

Put `SARVAM_API_KEY=...` in `.env` for real speech. Every Sarvam call is logged with its
estimated cost in `runs/ledger.jsonl`, and each room stops translating at `SETU_ROOM_BUDGET`
credits (default 15).

## Test on your network (phones, other laptops)

Browsers only open the camera over https, so serve both sides with a self-signed certificate
for your LAN address (here 10.124.0.108; it is also listed in `web/next.config.ts`):

```
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout certs/lan-key.pem -out certs/lan.pem \
  -subj "/CN=setu-lan" -addext "subjectAltName=IP:10.124.0.108,IP:127.0.0.1,DNS:localhost"
SETU_MOCK=1 uv run uvicorn setu.app:app --host 0.0.0.0 --port 8000 \
  --ssl-keyfile certs/lan-key.pem --ssl-certfile certs/lan.pem
cd web && npm run dev -- --hostname 0.0.0.0 --port 3000 --experimental-https \
  --experimental-https-key ../certs/lan-key.pem --experimental-https-cert ../certs/lan.pem
```

On each device, first open https://10.124.0.108:8000/health and accept the certificate warning
(otherwise the call socket is refused silently), then open https://10.124.0.108:3000.

## Layout

- `src/setu/`: FastAPI app (`app.py`), rooms and the translation pipeline (`rooms.py`),
  Sarvam and mock engines (`engines.py`, `sarvam.py`), audio framing (`audio.py`), call memory (`store.py`)
- `web/`: Next.js frontend
- `spike/`: day-1 latency and quality measurements
- `tests/test_room_mock.py`: two-person call against the mock engine
- `docs/ARCHITECTURE.md`: system design and load handling
