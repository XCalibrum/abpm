// SPDX-License-Identifier: LicenseRef-ABPM
import { SLEIGH, TASKS } from "./mascots";
import { Frame, Sky, Thing, type SceneProps } from "./scenes";

/**
 * Tło stylu `christmas` (logowanie, formularze publiczne): noc z księżycem, sanie Mikołaja z reniferami, ośnieżone
 * domki, duża choinka z prezentami i padający śnieg. Ruch jak w pozostałych stylach (klasy `wld-*` w `index.css`).
 */

const STARS = Array.from({ length: 46 }, (_, i) => ({ x: (i * 197.3) % 1200, y: (i * i * 31.7 + i * 13) % 420, r: 0.8 + (i % 3) * 0.6 }));
const FLAKES = Array.from({ length: 70 }, (_, i) => ({ x: (i * 173.9) % 1200, r: 1.6 + (i % 4) * 0.8, dur: 9 + (i % 7) * 1.7, delay: -((i * 2.9) % 19) }));
const LIGHTS = ["#ffd45c", "#ff5a5a", "#6fd0ff", "#ff9ad1"];

function House({ x, y, size, wall }: { x: number; y: number; size: number; wall: string }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <path d="M 0 60 h 150 v 100 h -150 Z" fill={wall} />
      <path d="M 104 8 h 22 v 40 h -22 Z" fill="#6a3a34" />
      <g className="wld-smoke" fill="#c9d2e8">
        <circle cx={118} cy={-8} r={9} />
        <circle cx={130} cy={-28} r={12} />
      </g>
      <path d="M -16 68 L 75 -8 L 166 68 Z" fill="#5a3842" />
      <path d="M -16 68 L 75 -8 L 166 68 Q 150 56, 136 62 Q 124 48, 108 44 Q 92 22, 75 14 Q 58 24, 44 42 Q 28 46, 18 62 Q 2 56, -16 68 Z" fill="#f4f7ff" />
      <path className="wld-glow" d="M 20 86 h 36 v 34 h -36 Z M 96 86 h 36 v 34 h -36 Z" fill="#ffd96a" />
      <path d="M 38 86 v 34 M 20 103 h 36 M 114 86 v 34 M 96 103 h 36" stroke="#7a5230" strokeWidth={3} />
      <path d="M 60 112 h 32 v 48 h -32 Z" fill="#3f2a1a" />
      <circle cx={76} cy={124} r={9} fill="none" stroke="#3f8a55" strokeWidth={5} />
      <circle cx={76} cy={133} r={3.5} fill="#e23b3b" />
    </g>
  );
}

function BigTree({ x, y, size }: { x: number; y: number; size: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <path d="M -16 -6 h 32 v 30 h -32 Z" fill="#6a4528" />
      <path d="M 0 -270 L 62 -188 L 36 -190 L 92 -108 L 60 -112 L 122 -8 C 40 8, -40 8, -122 -8 L -60 -112 L -92 -108 L -36 -190 L -62 -188 Z" fill="#1f6b45" stroke="#14492f" strokeWidth={4} strokeLinejoin="round" />
      <path d="M -44 -196 Q 0 -176, 40 -190 M -70 -118 Q 0 -86, 66 -116 M -100 -38 Q 0 2, 98 -36" fill="none" stroke="#f0c04a" strokeWidth={5} strokeLinecap="round" />
      {(
        [
          [-22, -216], [18, -206], [-34, -162], [10, -150], [40, -166], [-58, -96], [-14, -80], [30, -90], [62, -76], [-82, -30], [-38, -38], [8, -44], [54, -28], [90, -20],
        ] as const
      ).map(([cx, cy], i) => (
        <circle key={i} className="wld-glow" style={{ animationDelay: `${-(i % 5) * 0.55}s` }} cx={cx} cy={cy} r={7.5} fill={LIGHTS[i % LIGHTS.length]} />
      ))}
      <circle className="wld-glow" cy={-278} r={38} fill="#ffd45c" opacity={0.25} />
      <path d="M 0 -310 L 9 -285 L 35 -284 L 14 -268 L 22 -242 L 0 -258 L -22 -242 L -14 -268 L -35 -284 L -9 -285 Z" fill="#ffd45c" stroke="#a87c1c" strokeWidth={3} strokeLinejoin="round" />
    </g>
  );
}

export function ChristmasScene(props: SceneProps) {
  const [red = [], green = [], blue = []] = TASKS.christmas;
  return (
    <Frame world="christmas" {...props}>
      <Sky id="wld-christmas" top="#0b1538" bottom="#3b4f8c" />
      <g fill="#fff">
        {STARS.map((s, i) => (
          <circle key={i} cx={s.x} cy={s.y} r={s.r} opacity={0.7} />
        ))}
      </g>
      <circle cx={900} cy={230} r={92} fill="#f7f2d4" />
      <circle cx={900} cy={230} r={140} fill="#f7f2d4" opacity={0.12} />
      {/* sanie przelatują po niebie */}
      <Thing shapes={SLEIGH} x={0} y={330} size={1.15} anim="wld-across" dur={24} delay={-11} />
      <path d="M -20 570 C 160 470, 380 480, 560 560 S 960 460, 1220 540 L 1220 680 L -20 680 Z" fill="#b9c8ec" />
      <House x={330} y={470} size={0.9} wall="#a9584a" />
      <House x={560} y={500} size={0.7} wall="#5c7a9c" />
      <House x={700} y={478} size={0.82} wall="#c99a52" />
      <path d="M -20 640 C 200 604, 420 664, 640 636 S 1040 608, 1220 644 L 1220 820 L -20 820 Z" fill="#e6edfc" />
      <BigTree x={1010} y={712} size={1.15} />
      <BigTree x={130} y={690} size={0.75} />
      <Thing shapes={red} x={900} y={718} size={2.2} color="#f0c04a" />
      <Thing shapes={green} x={958} y={740} size={1.7} color="#f0c04a" turn={6} />
      <Thing shapes={blue} x={1090} y={724} size={2.4} color="#f0c04a" turn={-5} />
      <Thing shapes={red} x={1140} y={748} size={1.4} color="#f0c04a" />
      <Thing shapes={blue} x={200} y={710} size={1.5} color="#f0c04a" turn={-7} />
      <path d="M -20 742 C 260 714, 520 760, 760 736 S 1060 724, 1220 750 L 1220 820 L -20 820 Z" fill="#fbfdff" />
      <g fill="#fff">
        {FLAKES.map((f, i) => (
          <circle key={i} className="wld-snow" style={{ animationDuration: `${f.dur}s`, animationDelay: `${f.delay}s` }} cx={f.x} cy={-12} r={f.r} opacity={0.85} />
        ))}
      </g>
    </Frame>
  );
}
