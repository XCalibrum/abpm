// SPDX-License-Identifier: LicenseRef-ABPM
/** Nagrywanie z mikrofonu z wykrywaniem ciszy i zamiana na WAV 16 kHz mono (bez ffmpeg po stronie serwera). */

export const RATE = 16_000;
/** głośność (RMS), od której uznajemy, że ktoś mówi, i poniżej której jest cisza */
const SPEECH = 0.03;
const QUIET = 0.015;
const SILENCE_MS = 2000;
const NOTHING_MS = 10_000;
const TICK_MS = 100;

export type Ending = "silence" | "nothing" | "limit";

/** Decyzja o końcu nagrania na podstawie kolejnych pomiarów głośności. */
export function createSilenceDetector(maxSeconds: number) {
  let elapsed = 0;
  let quiet = 0;
  let spoke = false;
  return (level: number): Ending | null => {
    elapsed += TICK_MS;
    if (level >= SPEECH) spoke = true;
    quiet = level < QUIET ? quiet + TICK_MS : 0;
    if (elapsed >= maxSeconds * 1000) return "limit";
    if (spoke && quiet >= SILENCE_MS) return "silence";
    if (!spoke && elapsed >= NOTHING_MS) return "nothing";
    return null;
  };
}

export function encodeWav(samples: Float32Array, rate = RATE): Blob {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at: number, value: string) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return new Blob([view], { type: "audio/wav" });
}

async function toWav(recorded: Blob): Promise<Blob> {
  const ctx = new AudioContext();
  try {
    const audio = await ctx.decodeAudioData(await recorded.arrayBuffer());
    const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(audio.duration * RATE)), RATE);
    const source = offline.createBufferSource();
    source.buffer = audio;
    source.connect(offline.destination);
    source.start();
    return encodeWav((await offline.startRendering()).getChannelData(0));
  } finally {
    void ctx.close();
  }
}

export interface Recording {
  /** kończy nagranie i oddaje WAV */
  stop: () => Promise<Blob>;
  cancel: () => void;
}

export async function record(opts: { maxSeconds: number; onLevel: (level: number) => void; onEnd: (ending: Ending) => void }): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  const ctx = new AudioContext();
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 2048;
  ctx.createMediaStreamSource(stream).connect(analyser);
  const recorder = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.start();
  const detect = createSilenceDetector(opts.maxSeconds);
  const buffer = new Float32Array(analyser.fftSize);
  const timer = setInterval(() => {
    analyser.getFloatTimeDomainData(buffer);
    const level = Math.sqrt(buffer.reduce((sum, v) => sum + v * v, 0) / buffer.length);
    opts.onLevel(level);
    const ending = detect(level);
    if (ending) opts.onEnd(ending);
  }, TICK_MS);
  const release = () => {
    clearInterval(timer);
    stream.getTracks().forEach((track) => track.stop());
    void ctx.close();
  };
  return {
    stop: () =>
      new Promise<Blob>((resolve, reject) => {
        recorder.onstop = () => {
          release();
          toWav(new Blob(chunks, { type: recorder.mimeType })).then(resolve, reject);
        };
        recorder.stop();
      }),
    cancel: () => {
      recorder.onstop = null;
      if (recorder.state !== "inactive") recorder.stop();
      release();
    },
  };
}
