// Mic -> 24 kHz mono Int16 frames of 80 ms (1920 samples), the Inter-IIT format.
// Also reports frame loudness so the page can run a voice gate.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 24000;
    this.pos = 0;            // fractional read position into the input stream
    this.prev = 0;
    this.frame = new Int16Array(1920);
    this.n = 0;
    this.energy = 0;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    // linear resample from the context rate to 24 kHz
    while (this.pos < ch.length) {
      const i = Math.floor(this.pos);
      const f = this.pos - i;
      const a = i === 0 ? this.prev : ch[i - 1];
      const b = ch[i];
      const s = a + (b - a) * f;
      this.energy += s * s;
      this.frame[this.n++] = Math.max(-32768, Math.min(32767, s * 32767));
      if (this.n === 1920) {
        const rms = Math.sqrt(this.energy / 1920);
        this.port.postMessage({ pcm: this.frame.buffer, rms }, [this.frame.buffer]);
        this.frame = new Int16Array(1920);
        this.n = 0;
        this.energy = 0;
      }
      this.pos += this.ratio;
    }
    this.pos -= ch.length;
    this.prev = ch[ch.length - 1];
    return true;
  }
}
registerProcessor("setu-capture", Capture);
