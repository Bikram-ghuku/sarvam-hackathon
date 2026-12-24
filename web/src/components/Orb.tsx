"use client";

import { useEffect, useRef } from "react";
import type { Lang } from "@/lib/langs";

// Three lights that fold through each other inside the sphere. Each orb picks its own at random
// when it appears, a base hue and two neighbours, so no colour is tied to a language.
function randomPalette(): [number, number, number][] {
  const h = Math.random() * 360;
  const spread = 35 + Math.random() * 45;
  return [h, h + spread, h - spread * (1 + Math.random())].map((x) => hsl(x, 0.95, 0.5 + Math.random() * 0.12));
}

function hsl(h: number, s: number, l: number): [number, number, number] {
  const k = (n: number) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n: number) => l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1));
  return [f(0), f(8), f(4)];
}

type Props = {
  lang?: Lang;              // kept for callers; colours no longer depend on it
  level: () => number;      // live loudness, roughly 0..0.3
  thinking?: boolean;       // a translation for this person is on its way
  size?: number;            // css pixels
  muted?: boolean;
};

const VERT = `attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }`;

// Liquid light in a sphere: domain-warped noise for the fluid, fresnel for the rim,
// dark gaps between the filaments for depth, and a glow outside that follows the voice.
const FRAG = `
precision highp float;
uniform vec2 uRes;
uniform float uTime, uAmp, uThink, uMute;
uniform vec3 uA, uB, uC;

float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1,0)), u.x), mix(hash(i + vec2(0,1)), hash(i + vec2(1,1)), u.x), u.y);
}
float fbm(vec2 p){
  float v = 0.0, a = 0.5;
  mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
  for (int i = 0; i < 4; i++){ v += a * noise(p); p = m * p; a *= 0.5; }
  return v;
}

void main(){
  vec2 uv = (gl_FragCoord.xy - 0.5 * uRes) / (0.5 * uRes.y);
  float R = 0.74 + uAmp * 0.06;                 // sphere radius, breathes with the voice
  vec2 s = uv / R;
  float r = length(s);
  float t = uTime;

  // outer glow
  float glow = exp(-max(r - 1.0, 0.0) * (7.0 - uAmp * 3.0)) * (0.18 + uAmp * 0.55 + uThink * 0.15);
  glow *= smoothstep(1.3, 1.02, r);
  vec3 glowCol = mix(uA, uC, 0.5 + 0.5 * sin(t * 0.6));

  if (r > 1.0) {
    gl_FragColor = vec4(glowCol * glow, glow) * (1.0 - uMute * 0.7);
    return;
  }

  // sphere surface: bend the flow around the curve so it reads as volume
  float z = sqrt(1.0 - r * r);
  vec2 q = s / (0.6 + z * 0.8);

  // the fluid
  float spin = t * (0.25 + uThink * 0.6);
  mat2 rot = mat2(cos(spin), -sin(spin), sin(spin), cos(spin));
  vec2 p = rot * q * (0.85 + uAmp * 0.35);
  vec2 w1 = vec2(fbm(p + vec2(0.0, t * 0.3)), fbm(p + vec2(5.2, 1.3 - t * 0.25)));
  vec2 w2 = vec2(fbm(p + 3.0 * w1 + vec2(1.7, 9.2) + t * 0.15), fbm(p + 3.0 * w1 + vec2(8.3, 2.8)));
  float f = fbm(p + (2.6 + uAmp * 2.0) * w2);

  vec3 col = mix(uA, uB, smoothstep(0.25, 0.75, f));
  col = mix(col, uC, smoothstep(0.35, 0.9, w2.x));
  // filaments: bright ridges with dark water between them
  float ridge = smoothstep(0.3, 0.72, f) * (0.6 + 0.4 * smoothstep(0.2, 0.8, w1.y));
  float energy = 0.45 + uAmp * 1.0 + uThink * 0.35;
  col *= 0.18 + ridge * energy * 1.35;

  // fresnel rim and a core that stays dark like deep glass
  float fres = pow(1.0 - z, 2.2);
  col += mix(uB, uC, 0.5) * fres * (0.55 + uAmp * 0.8);
  col *= 0.65 + 0.35 * smoothstep(0.0, 0.9, r + ridge * 0.4);

  // a small specular highlight
  vec2 h = s - vec2(-0.38, 0.45);
  col += vec3(1.0) * exp(-dot(h, h) * 38.0) * 0.35;

  col = mix(col, vec3(dot(col, vec3(0.3, 0.59, 0.11))) * 0.6, uMute);
  float edge = smoothstep(1.0, 0.985, r);
  vec3 outCol = col * edge + glowCol * glow * (1.0 - edge);
  gl_FragColor = vec4(outCol, max(edge, glow));
}`;

/** Liquid light inside a dark sphere, like a voice assistant's orb. Flows faster and brighter
 *  with the voice, swirls while a translation is on its way. */
export function Orb({ level, thinking = false, size = 220, muted = false }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const palette = useRef<[number, number, number][] | null>(null);
  const live = useRef({ thinking, muted, level });
  useEffect(() => { live.current = { thinking, muted, level }; }, [thinking, muted, level]);

  useEffect(() => {
    const canvas = ref.current!;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = canvas.height = Math.round(size * dpr);
    const gl = canvas.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: true });
    if (!gl) return;

    const sh = (type: number, src: string) => {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src);
      gl.compileShader(s);
      return s;
    };
    const prog = gl.createProgram()!;
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    gl.useProgram(prog);

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);

    const u = (n: string) => gl.getUniformLocation(prog, n);
    const [uRes, uTime, uAmp, uThink, uMute] = ["uRes", "uTime", "uAmp", "uThink", "uMute"].map(u);
    palette.current ??= randomPalette();
    const [a, b, c] = palette.current;
    gl.uniform3f(u("uA"), ...a);
    gl.uniform3f(u("uB"), ...b);
    gl.uniform3f(u("uC"), ...c);
    gl.uniform2f(uRes, canvas.width, canvas.height);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0, amp = 0, think = 0, mute = 0, t = Math.random() * 50, last = performance.now();
    const frame = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const L = live.current;
      const target = L.muted ? 0 : Math.min(1, L.level() * 6);
      amp += (target - amp) * (target > amp ? 0.3 : 0.06);
      think += ((L.thinking ? 1 : 0) - think) * 0.05;
      mute += ((L.muted ? 1 : 0) - mute) * 0.1;
      t += dt * (reduce ? 0.15 : 0.6 + amp * 1.8 + think * 1.2);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform1f(uTime, t);
      gl.uniform1f(uAmp, amp);
      gl.uniform1f(uThink, think);
      gl.uniform1f(uMute, mute);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      // free GPU objects but keep the context: React may mount this canvas again (dev mode)
      gl.deleteBuffer(buf);
      gl.deleteProgram(prog);
    };
  }, [size]);

  return <canvas ref={ref} aria-hidden style={{ width: size, height: size }} />;
}
