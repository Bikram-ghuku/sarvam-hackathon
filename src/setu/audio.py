"""Audio framing, following the Inter-IIT protocol: 24 kHz mono s16le, 80 ms frames."""

import io
import wave

import numpy as np
import soxr

RATE = 24000
FRAME_MS = 80
FRAME_SAMPLES = RATE * FRAME_MS // 1000      # 1920
FRAME_BYTES = FRAME_SAMPLES * 2              # 3840
STT_RATE = 16000                             # Sarvam realtime STT accepts 8k/16k only


def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as w:
        assert w.getsampwidth() == 2, "need 16-bit wav"
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        if w.getnchannels() > 1:
            pcm = pcm.reshape(-1, w.getnchannels()).mean(axis=1).astype(np.int16)
        return pcm, w.getframerate()


def to_rate(pcm: np.ndarray, src: int, dst: int = RATE) -> np.ndarray:
    if src == dst:
        return pcm
    return soxr.resample(pcm, src, dst).astype(np.int16)


def write_wav(path, pcm: np.ndarray, rate: int = RATE) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.astype(np.int16).tobytes())


def frames(pcm: np.ndarray):
    """Yield 80 ms frames of bytes; the last one is zero-padded."""
    for i in range(0, len(pcm), FRAME_SAMPLES):
        f = pcm[i:i + FRAME_SAMPLES]
        if len(f) < FRAME_SAMPLES:
            f = np.pad(f, (0, FRAME_SAMPLES - len(f)))
        yield f.tobytes()


class Downsampler:
    """Streaming 24 kHz -> 16 kHz for the STT socket, frame by frame."""

    def __init__(self):
        self._rs = soxr.ResampleStream(RATE, STT_RATE, 1, dtype="int16")

    def __call__(self, frame: bytes, last: bool = False) -> bytes:
        return self._rs.resample_chunk(np.frombuffer(frame, dtype=np.int16), last=last).tobytes()


def mulaw_encode(pcm16: bytes) -> bytes:
    """G.711 mu-law: 16-bit PCM -> 8-bit. Halves call-audio bandwidth (16 kHz: 128 kbps)."""
    x = np.frombuffer(pcm16, dtype=np.int16).astype(np.int32)
    sign = (x < 0)
    x = np.minimum(np.abs(x), 32635) + 0x84
    exp = np.floor(np.log2(x)).astype(np.int32) - 7
    mant = (x >> (exp + 3)) & 0x0F
    out = ~((sign.astype(np.int32) << 7) | (exp << 4) | mant) & 0xFF
    return out.astype(np.uint8).tobytes()
