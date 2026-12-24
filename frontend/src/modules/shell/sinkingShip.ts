// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Statki zatapiane błędnym hasłem, rysowane na płótnie morza (`OceanBackdrop`), więc w tej samej kresce co statki na
 * horyzoncie. Przebieg: żaglowiec wyłania się z mgły na linii wody, dostaje wstrząs, przechyla się na dziób, schodzi
 * pod falę i opada w głąb. Towarzyszą mu plusk, kręgi na wodzie i bąbelki. Wszystko wynika z numeru próby i postępu
 * (0..1), bez stanu między klatkami.
 */
import { drawShip, seeded, waterlineY } from "@/shared/ocean";

export interface SunkShip {
  key: number;
  /** pozycja na horyzoncie (% szerokości), zawsze z boku, żeby formularz nie zasłaniał statku */
  x: number;
  /** długość statku (px) */
  length: number;
  /** czas całej sceny (s) */
  dur: number;
  /** końcowe przechylenie (rad) */
  tilt: number;
  /** 1 = dziób w prawo, -1 = w lewo */
  dir: 1 | -1;
}

export function makeSunkShip(seed: number): SunkShip {
  // nieparzyste próby toną z lewej, parzyste z prawej
  const left = seed % 2 === 1;
  return {
    key: seed,
    x: (left ? 9 : 73) + seeded(seed) * 18,
    length: 118 + seeded(seed + 17) * 34,
    dur: 7 + seeded(seed + 31) * 1.5,
    tilt: 0.7 + seeded(seed + 47) * 0.45,
    dir: left ? 1 : -1,
  };
}

const clamp = (v: number) => Math.min(1, Math.max(0, v));
/** Płynne przejście 0 → 1 na odcinku `from`..`to`. */
const ramp = (k: number, from: number, to: number) => {
  const t = clamp((k - from) / (to - from));
  return t * t * (3 - 2 * t);
};

/** Położenie kadłuba dla postępu `k` (0..1): przechył (rad), zanurzenie (ułamek długości) i krycie. */
export function sinkPose(k: number, tilt: number) {
  // wstrząs: gasnące kołysanie tuż po trafieniu
  const jolt = k > 0.1 && k < 0.34 ? Math.sin((k - 0.1) * 75) * 0.09 * (1 - ramp(k, 0.1, 0.34)) : 0;
  const list = ramp(k, 0.18, 0.62);
  return {
    roll: jolt + tilt * list,
    // najpierw powoli nabiera wody, potem opada coraz szybciej
    depth: 0.14 * list + 0.75 * ramp(k, 0.38, 0.72) + 2.4 * clamp((k - 0.6) / 0.4) ** 1.6,
    alpha: ramp(k, 0, 0.09) * (1 - ramp(k, 0.74, 1)),
  };
}

interface SinkScene {
  w: number;
  line: number;
  time: number;
  above: Path2D;
  below: Path2D;
}

/** Kręgi i piana w miejscu, w którym kadłub schodzi pod wodę. */
function drawSplash(ctx: CanvasRenderingContext2D, x: number, y: number, L: number, k: number) {
  for (let i = 0; i < 4; i += 1) {
    const age = clamp((k - 0.2 - i * 0.13) / 0.34);
    if (age <= 0 || age >= 1) continue;
    ctx.strokeStyle = `rgba(255,255,255,${0.9 * (1 - age)})`;
    ctx.lineWidth = 2.4 * (1 - age) + 0.6;
    ctx.beginPath();
    ctx.ellipse(x, y, L * (0.3 + age * 0.75), 3 + age * 11, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  // krople wyrzucone w chwili, gdy kadłub znika pod wodą
  const t = clamp((k - 0.5) / 0.2);
  if (t <= 0 || t >= 1) return;
  ctx.fillStyle = `rgba(255,255,255,${1 - t})`;
  for (let i = 0; i < 18; i += 1) {
    const vx = (seeded(i + 3) - 0.5) * L * 1.1;
    const up = L * (0.2 + seeded(i + 29) * 0.34);
    ctx.beginPath();
    ctx.arc(x + vx * t, y - up * 4 * t * (1 - t), 1.2 + seeded(i + 53) * 2, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** Bąbelki uciekające z wraku ku powierzchni. */
function drawBubbles(ctx: CanvasRenderingContext2D, ship: SunkShip, x: number, line: number, k: number) {
  for (let i = 0; i < 34; i += 1) {
    const born = 0.3 + seeded(ship.key * 100 + i) * 0.55;
    const age = (k - born) / 0.16;
    if (age <= 0 || age >= 1) continue;
    const from = line + Math.max(8, sinkPose(born, ship.tilt).depth * ship.length);
    const y = from - (from - line) * age;
    const bx = x + (seeded(ship.key * 200 + i) - 0.5) * ship.length * 0.8 + Math.sin(age * 9 + i) * 4;
    const r = 1.5 + seeded(i + 71) * 3.5;
    ctx.strokeStyle = `rgba(230,246,255,${0.85 * (1 - age * 0.5)})`;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(bx, y, r, 0, Math.PI * 2);
    ctx.stroke();
  }
}

/** Jedna klatka tonięcia: kadłub nad i pod linią wody, potem plusk i bąbelki. */
export function drawSinkingShip(ctx: CanvasRenderingContext2D, ship: SunkShip, k: number, { w, line, time, above, below }: SinkScene) {
  const pose = sinkPose(k, ship.tilt);
  const L = ship.length;
  const x = (ship.x / 100) * w + ship.dir * L * 0.25 * ramp(k, 0.2, 1);
  const y = waterlineY(x, line, time) + pose.depth * L;
  const style = { dir: ship.dir, roll: ship.dir * pose.roll, time, accent: "#c0392b", outline: true };
  for (const [clip, alpha] of [[above, pose.alpha], [below, pose.alpha * 0.6]] as const) {
    ctx.save();
    ctx.clip(clip);
    ctx.globalAlpha = alpha;
    drawShip(ctx, "schooner", x, y, L, style);
    ctx.restore();
  }
  ctx.save();
  drawBubbles(ctx, ship, x, line, k);
  drawSplash(ctx, x, waterlineY(x, line, time), L, k);
  ctx.restore();
}
