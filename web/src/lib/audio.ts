// Mic capture with a voice gate, and playback of translated voice.
import { BASE } from "./api";

const FRAME_MS = 80;
const PREROLL = 4;         // frames kept before speech opens (320 ms), so first syllables survive
const HANGOVER = 5;        // frames of quiet before the gate closes (400 ms)
const PAUSE = 3;           // frames of quiet before the server is told "maybe done" (240 ms)

export class Mic {
  private ctx?: AudioContext;
  private node?: AudioWorkletNode;
  private src?: MediaStreamAudioSourceNode;
  private floor = 0.004;
  private open = false;
  private quiet = 0;
  private preroll: ArrayBuffer[] = [];
  private paused = false;
  private clip?: AudioBufferSourceNode;
  muted = false;

  constructor(
    private onFrame: (pcm: ArrayBuffer) => void,
    private onSpeechEnd: () => void,
    private onLevel?: (level: number, speaking: boolean) => void,
    private echoLevel: () => number = () => 0,
    private onPause?: (paused: boolean) => void,
  ) {}

  async start(stream: MediaStream) {
    this.ctx = new AudioContext();
    await this.ctx.audioWorklet.addModule(`${BASE}/worklets/capture.js`);
    this.src = this.ctx.createMediaStreamSource(stream);
    this.node = new AudioWorkletNode(this.ctx, "setu-capture");
    this.node.port.onmessage = (e) => this.frame(e.data.pcm, e.data.rms);
    this.src.connect(this.node);
  }

  /** Send a recorded clip into the call as if it were spoken into the mic. The real mic is
   *  unplugged while it plays (so the room doesn't leak in) and you hear the clip locally. */
  async playClip(url: string, onEnd: () => void) {
    if (!this.ctx || !this.node) throw new Error("The microphone has not started yet");
    this.stopClip();
    const data = await (await fetch(url)).arrayBuffer();
    const buf = await this.ctx.decodeAudioData(data);   // resampled to the context's rate
    await this.ctx.resume();
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    this.src?.disconnect();
    src.connect(this.node);
    src.connect(this.ctx.destination);
    src.onended = () => {
      if (this.clip !== src) return;
      this.clip = undefined;
      src.disconnect();
      if (this.node) this.src?.connect(this.node);
      onEnd();
    };
    this.clip = src;
    src.start();
  }

  stopClip() {
    this.clip?.stop();                // fires onended, which plugs the mic back in
  }

  private frame(pcm: ArrayBuffer, rms: number) {
    if (this.muted && !this.clip) {
      if (this.open) this.close();
      this.onLevel?.(0, false);
      return;
    }
    // slow-moving noise floor, only learned while not speaking
    if (!this.open) this.floor = this.floor * 0.95 + Math.min(rms, 0.05) * 0.05;
    // Echo guard: while others are playing through the speakers, the mic must be clearly
    // louder than that playback to count as you speaking. Headphones make this unnecessary.
    const loud = rms > Math.max(0.012, this.floor * 3, this.echoLevel() * 0.5);
    if (loud) {
      this.quiet = 0;
      if (this.paused) { this.paused = false; this.onPause?.(false); }
      if (!this.open) {
        this.open = true;
        this.preroll.forEach((f) => this.onFrame(f));
        this.preroll = [];
      }
    } else if (this.open && ++this.quiet === PAUSE) {
      this.paused = true;
      this.onPause?.(true);
    } else if (this.open && this.quiet >= HANGOVER) {
      this.onFrame(pcm);
      this.close();
      this.onLevel?.(rms, false);
      return;
    }
    if (this.open) this.onFrame(pcm);
    else {
      this.preroll.push(pcm);
      if (this.preroll.length > PREROLL) this.preroll.shift();
    }
    this.onLevel?.(rms, this.open);
  }

  private close() {
    this.open = false;
    this.quiet = 0;
    this.paused = false;
    this.onSpeechEnd();
  }

  stop() {
    if (this.clip) { this.clip.onended = null; this.clip.stop(); this.clip = undefined; }
    this.src?.disconnect();
    this.node?.disconnect();
    this.ctx?.close();
  }
}

export const FRAME_DURATION_MS = FRAME_MS;

const MULAW = (() => {
  const t = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const u = ~i & 0xff;
    const e = (u >> 4) & 7;
    const v = ((((u & 0x0f) << 3) + 0x84) << e) - 0x84;
    t[i] = (u & 0x80 ? -v : v) / 32768;
  }
  return t;
})();

export function mulawToFloat(b: Uint8Array): Float32Array {
  const out = new Float32Array(b.length);
  for (let i = 0; i < b.length; i++) out[i] = MULAW[b[i]];
  return out;
}

export function pcm16ToFloat(b: Uint8Array): Float32Array {
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
  const out = new Float32Array(b.byteLength >> 1);
  for (let i = 0; i < out.length; i++) out[i] = v.getInt16(i * 2, true) / 32768;
  return out;
}

/** Plays a live audio stream per speaker slot with a small jitter buffer. Reports when a slot is
 *  audible (for speaking rings and ducking) and the current output level (for the echo guard). */
export class StreamPlayer {
  private next: Record<number, number> = {};
  private ends: Record<number, number> = {};
  private gains: Record<number, GainNode> = {};
  private meters: Record<number, AnalyserNode> = {};
  private out: GainNode;
  private analyser: AnalyserNode;
  private buf = new Float32Array(512);

  constructor(
    private ctx: AudioContext,
    private rate: number,
    private jitter: number,          // seconds of buffer before playback starts
    private maxBacklog: number,      // drop new audio once this far behind, to stay live
    private onActive: (slot: number, active: boolean) => void,
  ) {
    this.out = ctx.createGain();
    this.analyser = ctx.createAnalyser();
    this.analyser.fftSize = 512;
    this.out.connect(this.analyser);
    this.out.connect(ctx.destination);
  }

  set volume(v: number) { this.out.gain.value = v; }

  setSlotGain(slot: number, g: number) {
    const node = this.gain(slot);
    node.gain.setTargetAtTime(g, this.ctx.currentTime, 0.08);
  }

  private gain(slot: number) {
    if (!this.gains[slot]) {
      this.gains[slot] = this.ctx.createGain();
      this.gains[slot].connect(this.out);
      this.meters[slot] = this.ctx.createAnalyser();
      this.meters[slot].fftSize = 512;
      this.gains[slot].connect(this.meters[slot]);
    }
    return this.gains[slot];
  }

  private rms(a: AnalyserNode): number {
    a.getFloatTimeDomainData(this.buf);
    let e = 0;
    for (const x of this.buf) e += x * x;
    return Math.sqrt(e / this.buf.length);
  }

  /** Everything this player is outputting (for the echo guard). */
  level(): number { return this.rms(this.analyser); }

  /** What one speaker sounds like right now (for their orb). */
  slotLevel(slot: number): number { return this.meters[slot] ? this.rms(this.meters[slot]) : 0; }

  play(slot: number, samples: Float32Array) {
    if (!samples.length) return;
    const buf = this.ctx.createBuffer(1, samples.length, this.rate);
    buf.copyToChannel(samples as Float32Array<ArrayBuffer>, 0);
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.gain(slot));
    const now = this.ctx.currentTime;
    let at = this.next[slot] ?? 0;
    if (at < now) at = now + this.jitter;            // a gap: start again with a fresh buffer
    else if (at - now > this.maxBacklog) return;      // too far behind live: drop to catch up
    src.start(at);
    this.next[slot] = at + buf.duration;
    if (!this.ends[slot] || this.ends[slot] < now) this.onActive(slot, true);
    this.ends[slot] = this.next[slot];
    src.onended = () => {
      if (this.ctx.currentTime >= (this.ends[slot] ?? 0) - 0.01) this.onActive(slot, false);
    };
  }
}
