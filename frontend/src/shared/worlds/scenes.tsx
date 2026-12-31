// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";
import { cn } from "../cn";
import { Mascot, Shapes } from "./Mascot";
import { METEOR, SHOTS, TASKS, type Shape, VARIANTS, type WorldId } from "./mascots";

/**
 * Tła stylów `volcano`, `space`, `dungeon` i `elves` (logowanie, formularze publiczne). Tylko ozdoba: nie łapią
 * kliknięć i stoją przy ograniczonym ruchu (klasy `wld-*` w `index.css`). `flock` = false chowa małe postacie.
 */
export interface SceneProps {
  flock?: boolean;
  className?: string;
}

const STARS = Array.from({ length: 70 }, (_, i) => ({ x: (i * 197.3) % 1200, y: (i * i * 37.7 + i * 11) % 520, r: 0.7 + (i % 3) * 0.6 }));
const SPARKS = Array.from({ length: 22 }, (_, i) => ({ left: (i * 43.7) % 100, top: 45 + ((i * 17.3) % 50), size: 3 + (i % 3) * 2, dur: 5 + (i % 6) * 1.3, delay: -(i * 0.8) }));

const FLOCK = [
  { left: 5, bottom: 3, width: 7, color: "#b5473a", delay: 0 },
  { left: 14, bottom: 1, width: 5, color: "#3f8a6c", delay: -1.2 },
  { left: 78, bottom: 2, width: 7.5, color: "#2f6f9f", delay: -0.6 },
  { left: 89, bottom: 6, width: 4.5, color: "#c9822f", delay: -1.8 },
  // dalsze miejsca zajmuje tylko kompania krasnoludów (więcej odmian)
  { left: 22, bottom: 4, width: 5.5, color: "#7a4fa0", delay: -2.4 },
  { left: 68, bottom: 1, width: 6, color: "#2f8a86", delay: -0.3 },
] as const;

function Frame({ world, flock = true, className, sparks, children }: SceneProps & { world: WorldId; sparks?: string; children: ReactNode }) {
  return (
    <div aria-hidden data-testid={`world-${world}`} className={cn("wld-scene pointer-events-none overflow-hidden", className)}>
      <svg viewBox="0 0 1200 800" preserveAspectRatio="xMidYMax slice" className="absolute inset-0 h-full w-full">
        {children}
      </svg>
      {flock &&
        FLOCK.slice(0, Math.max(4, VARIANTS[world].length)).map((p, i) => (
          <div key={p.left} className="wld-hop absolute" style={{ left: `${p.left}%`, bottom: `${p.bottom}%`, width: `${p.width}%`, maxWidth: 96, minWidth: 34, animationDelay: `${p.delay}s` }}>
            <Mascot world={world} variant={i} color={p.color} still viewBox="0 -24 160 206" className="h-auto w-full" />
          </div>
        ))}
      {sparks &&
        SPARKS.map((s, i) => (
          <span key={i} className="wld-spark" style={{ left: `${s.left}%`, top: `${s.top}%`, width: s.size, height: s.size, background: sparks, boxShadow: `0 0 ${s.size * 2}px ${sparks}`, animationDuration: `${s.dur}s`, animationDelay: `${s.delay}s` }} />
        ))}
    </div>
  );
}

function Sky({ id, top, bottom }: { id: string; top: string; bottom: string }) {
  return (
    <>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={top} />
          <stop offset="1" stopColor={bottom} />
        </linearGradient>
      </defs>
      <rect width="1200" height="800" fill={`url(#${id})`} />
    </>
  );
}

const Stars = () => (
  <g fill="#fff">
    {STARS.map((s, i) => (
      <circle key={i} cx={s.x} cy={s.y} r={s.r} opacity={0.65} />
    ))}
  </g>
);

/** Kształty z danych w podanym miejscu; `anim` to klasa ruchu. */
function Thing({ shapes, x, y, size, anim, dur, delay, color = "#e0b04a", turn = 0 }: { shapes: readonly Shape[]; x: number; y: number; size: number; anim?: string; dur?: number; delay?: number; color?: string; turn?: number }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <g className={anim} style={{ animationDuration: dur ? `${dur}s` : undefined, animationDelay: delay ? `${delay}s` : undefined }}>
        <g transform={`rotate(${turn}) scale(${size})`}>
          <Shapes shapes={shapes} color={color} />
        </g>
      </g>
    </g>
  );
}

const PTERO: readonly Shape[] = [
  ["M -4 0 C -16 -18, -34 -22, -50 -16 C -40 -12, -36 -8, -34 -2 C -26 -8, -20 -4, -18 2 C -12 -2, -8 0, -4 4 Z M 6 0 C 18 -18, 36 -22, 52 -16 C 42 -12, 38 -8, 36 -2 C 28 -8, 22 -4, 20 2 C 14 -2, 10 0, 6 4 Z", "#a85a3c", "#6f3522", 1.2],
  ["M -8 2 C -4 -4, 8 -4, 12 0 L 30 -6 L 16 6 C 8 10, -4 8, -8 2 Z", "#c06a44", "#6f3522", 1.2],
  ["M 12 0 L 6 -12 L 16 -2 Z", "#e8843c"],
];

/** Długa szyja w oddali. */
const SAURO: readonly Shape[] = [
  ["M -60 0 C -40 -6, -34 -30, -6 -34 C 14 -36, 30 -28, 36 -18 C 44 -34, 46 -62, 52 -70 C 58 -78, 74 -74, 70 -66 C 66 -62, 62 -64, 60 -60 C 58 -40, 56 -20, 46 -8 L 40 -2 L 40 14 L 30 14 L 28 2 L 4 4 L 2 14 L -8 14 L -10 0 C -28 2, -44 4, -60 0 Z", "#6a3a3a"],
];

export function VolcanoScene(props: SceneProps) {
  return (
    <Frame world="volcano" sparks="#ffb13d" {...props}>
      <Sky id="wld-volcano" top="#221327" bottom="#c4502a" />
      <Thing shapes={METEOR} x={200} y={90} size={1.6} turn={28} anim="wld-fall" dur={7} />
      <Thing shapes={METEOR} x={760} y={40} size={1.1} turn={34} anim="wld-fall" dur={9} delay={-3} />
      <Thing shapes={METEOR} x={1010} y={110} size={0.8} turn={22} anim="wld-fall" dur={11} delay={-6} />
      <g className="wld-smoke" fill="#4a3540">
        <circle cx={600} cy={210} r={46} />
        <circle cx={646} cy={160} r={60} />
        <circle cx={560} cy={120} r={50} />
        <circle cx={640} cy={70} r={70} />
      </g>
      <path d="M 210 620 L 540 260 L 600 282 L 660 260 L 990 620 Z" fill="#3b2328" />
      <path d="M 600 282 L 660 260 L 990 620 L 720 620 Z" fill="#2c1a20" />
      <g className="wld-glow" fill="none" stroke="#ff7a1f" strokeLinecap="round">
        <path d="M 572 278 C 566 330, 530 350, 536 402 C 540 448, 490 476, 482 540" strokeWidth={13} />
        <path d="M 628 276 C 640 320, 622 356, 660 400 C 690 434, 682 488, 730 556" strokeWidth={10} />
        <path d="M 600 284 C 600 312, 588 330, 600 358" strokeWidth={8} />
      </g>
      <ellipse className="wld-glow" cx={600} cy={268} rx={62} ry={13} fill="#ffb13d" />
      <path d="M -20 640 L 80 520 L 190 590 L 280 548 L 420 640 Z M 800 650 L 930 540 L 1010 590 L 1110 500 L 1220 640 Z" fill="#32202a" />
      <Thing shapes={SAURO} x={250} y={610} size={1.5} anim="wld-bob" dur={6} />
      <Thing shapes={PTERO} x={0} y={180} size={1.4} anim="wld-across" dur={32} delay={-9} />
      <Thing shapes={PTERO} x={0} y={260} size={0.9} anim="wld-across" dur={44} delay={-30} />
      <Thing shapes={PTERO} x={0} y={120} size={0.7} anim="wld-across" dur={52} delay={-14} />
      <path className="wld-glow" d="M -20 646 C 180 622, 420 664, 640 642 S 1000 624, 1220 650 L 1220 710 C 1000 694, 820 720, 600 704 S 200 694, -20 712 Z" fill="#ff6a1f" />
      <path d="M 40 672 h 90 M 380 678 h 120 M 760 670 h 70 M 1000 676 h 110" stroke="#ffd34d" strokeWidth={6} strokeLinecap="round" className="wld-flicker" />
      <path d="M -20 712 C 200 686, 420 722, 640 708 S 1040 682, 1220 710 L 1220 800 L -20 800 Z" fill="#2a1a1e" />
      {[60, 1140, 330].map((x, i) => (
        <path key={x} transform={`translate(${x} 750) scale(${i === 2 ? 0.7 : 1.1})`} d="M 0 0 C -6 -40, -40 -60, -70 -58 C -40 -48, -22 -30, -10 0 Z M 0 0 C 0 -50, 10 -80, 36 -96 C 24 -66, 18 -36, 10 0 Z M 0 0 C 14 -34, 44 -50, 76 -44 C 46 -36, 28 -20, 14 0 Z" fill="#4f7a3c" />
      ))}
    </Frame>
  );
}

const SHIP: readonly Shape[] = [
  ["M -46 0 C -60 -6, -76 -2, -88 0 C -76 2, -60 6, -46 0 Z", "#ffb13d"],
  ["M -46 -12 C -20 -20, 20 -18, 46 0 C 20 18, -20 20, -46 12 Z", "#cfd8e8", "#6d7b98", 1.6],
  ["M -30 -14 L -46 -30 L -22 -16 Z M -30 14 L -46 30 L -22 16 Z", "AGENT", "#fff", 1.2],
  ["M 4 -8 a 8 8 0 1 0 0.1 0 Z", "#8fd8ff", "#4a5a7c", 1.4],
  ["M -20 -8 a 5 5 0 1 0 0.1 0 Z", "#8fd8ff", "#4a5a7c", 1.2],
];

export function SpaceScene(props: SceneProps) {
  const [asteroid = [], ufo = []] = TASKS.space;
  return (
    <Frame world="space" {...props}>
      <Sky id="wld-space" top="#070a1c" bottom="#27215a" />
      <Stars />
      <ellipse cx={360} cy={220} rx={300} ry={90} fill="#6a3f9c" opacity={0.16} />
      <ellipse cx={880} cy={420} rx={260} ry={110} fill="#2f7fa8" opacity={0.14} />
      <circle cx={940} cy={170} r={76} fill="#d9a066" />
      <path d="M 870 146 q 70 18 140 0 M 866 188 q 74 22 148 -2" fill="none" stroke="#b97f4a" strokeWidth={14} strokeLinecap="round" />
      <ellipse cx={940} cy={176} rx={132} ry={26} fill="none" stroke="#e9d3a8" strokeWidth={8} opacity={0.75} transform="rotate(-16 940 176)" />
      <circle cx={180} cy={130} r={30} fill="#6fa8d8" />
      <path d="M 166 118 q 14 -8 26 4 q -8 10 -18 6 Z M 172 142 q 12 -4 18 6 q -10 8 -18 -6 Z" fill="#7cc077" />
      <Thing shapes={asteroid} x={0} y={320} size={1.7} anim="wld-across" dur={60} delay={-11} color="#8795ac" />
      <Thing shapes={asteroid} x={0} y={430} size={0.9} anim="wld-across" dur={46} delay={-30} color="#8795ac" />
      <Thing shapes={asteroid} x={0} y={90} size={0.7} anim="wld-across" dur={52} delay={-4} color="#8795ac" />
      <Thing shapes={SHIP} x={0} y={250} size={1.1} anim="wld-across" dur={22} delay={-6} color="#c4503f" />
      <Thing shapes={SHIP} x={0} y={520} size={0.7} anim="wld-across" dur={30} delay={-21} color="#3f8a6c" />
      <Thing shapes={ufo} x={420} y={330} size={2.2} anim="wld-bob" dur={5} color="#c96fd0" />
      <Thing shapes={ufo} x={780} y={110} size={1.3} anim="wld-bob" dur={7} delay={-2} color="#4ab8c4" />
      <path d="M -20 660 C 200 610, 420 668, 620 644 S 1000 610, 1220 656 L 1220 800 L -20 800 Z" fill="#646a80" />
      <path d="M -20 720 C 260 690, 520 736, 760 712 S 1060 700, 1220 724 L 1220 800 L -20 800 Z" fill="#474c62" />
      {([[140, 700, 40], [430, 752, 62], [700, 682, 26], [980, 746, 48], [1120, 690, 22]] as const).map(([x, y, r]) => (
        <g key={x}>
          <ellipse cx={x} cy={y} rx={r} ry={r * 0.3} fill="#363a4e" />
          <ellipse cx={x} cy={y + r * 0.08} rx={r * 0.72} ry={r * 0.18} fill="#2b2e40" />
        </g>
      ))}
      <path d="M 320 660 v -74" stroke="#c9d1e0" strokeWidth={4} />
      <path d="M 320 588 h 46 l -10 14 l 10 14 h -46 Z" fill="#e0b04a" />
    </Frame>
  );
}

function Torch({ x, y }: { x: number; y: number }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <circle className="wld-glow" r={46} fill="#ff9a2a" opacity={0.16} />
      <path d="M -5 6 L 5 6 L 3 44 L -3 44 Z" fill="#6a4528" />
      <path d="M -10 2 h 20 v 8 h -20 Z" fill="#4a5262" />
      <path className="wld-flicker" d="M 0 -30 C 12 -16, 14 -4, 6 2 L -8 2 C -14 -6, -8 -14, -4 -16 C -4 -22, -2 -26, 0 -30 Z" fill="#ff8a2a" />
      <path className="wld-flicker" d="M 0 -14 C 6 -6, 6 0, 2 2 L -4 2 C -7 -3, -3 -8, 0 -14 Z" fill="#ffd34d" />
    </g>
  );
}

export function DungeonScene(props: SceneProps) {
  const [fiend = []] = TASKS.dungeon;
  return (
    <Frame world="dungeon" sparks="#ff8a2a" {...props}>
      <Sky id="wld-dungeon" top="#15121c" bottom="#3d2b30" />
      <path d="M -20 0 H 1220 V 90 L 1150 170 L 1100 80 L 1010 130 L 940 60 L 850 190 L 790 76 L 690 120 L 620 50 L 540 150 L 470 66 L 380 128 L 300 56 L 210 180 L 140 70 L 70 130 L -20 90 Z" fill="#221c2a" />
      <path d="M -20 250 C 60 300, 40 460, 110 560 L 150 660 L -20 660 Z M 1220 220 C 1130 300, 1170 440, 1090 560 L 1050 660 L 1220 660 Z" fill="#2a2230" />
      {/* kolumny i łuk kopalni */}
      <g fill="#4a3d48">
        <path d="M 300 640 V 330 h 54 v 310 Z M 846 640 V 330 h 54 v 310 Z" />
        <path d="M 282 330 h 90 v -30 h -90 Z M 828 330 h 90 v -30 h -90 Z M 282 640 h 90 v 24 h -90 Z M 828 640 h 90 v 24 h -90 Z" />
      </g>
      <path d="M 354 340 C 420 180, 780 180, 846 340 L 846 640 L 354 640 Z" fill="#100d16" />
      <path d="M 354 340 C 420 180, 780 180, 846 340" fill="none" stroke="#5a4a56" strokeWidth={30} />
      <ellipse className="wld-glow" cx={600} cy={620} rx={190} ry={70} fill="#ff6a1f" opacity={0.3} />
      <Torch x={327} y={430} />
      <Torch x={873} y={430} />
      <Torch x={120} y={470} />
      <Torch x={1080} y={470} />
      <Thing shapes={fiend} x={540} y={560} size={3} anim="wld-bob" dur={2.4} color="#e0b04a" />
      <Thing shapes={fiend} x={680} y={580} size={2.2} anim="wld-bob" dur={2} delay={-0.8} color="#e0b04a" />
      <Thing shapes={SHOTS.dungeon} x={440} y={520} size={2.4} anim="wld-spin" dur={1.4} />
      <path d="M -20 654 C 200 630, 420 668, 640 650 S 1000 636, 1220 660 L 1220 800 L -20 800 Z" fill="#332831" />
      <g className="wld-glow" fill="none" stroke="#ff7a1f" strokeWidth={6} strokeLinecap="round">
        <path d="M 90 700 l 70 18 l 40 -12 l 80 34" />
        <path d="M 520 690 l 60 30 l 52 -14 l 40 40 l 70 6" />
        <path d="M 900 716 l 56 -20 l 44 26 l 90 -10" />
      </g>
      {/* skrzynia ze złotem i kryształy */}
      <path d="M 186 708 h 80 v 40 h -80 Z M 186 708 q 40 -34 80 0 Z" fill="#7a5230" />
      <path d="M 200 706 q 26 -20 52 0 Z" fill="#f0cd52" />
      <path d="M 1010 752 l 16 -56 l 18 56 Z M 1036 754 l 26 -40 l 8 42 Z M 990 754 l 2 -34 l 18 34 Z" fill="#6fd6e8" opacity={0.85} />
    </Frame>
  );
}

function Tree({ x, y, size, dark }: { x: number; y: number; size: number; dark?: boolean }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <path d="M -16 0 C -10 -60, -8 -120, -10 -160 L 12 -160 C 10 -110, 12 -60, 20 0 Z" fill={dark ? "#3a2b26" : "#5a3f2c"} />
      <g className="wld-sway" fill={dark ? "#1e4a3c" : "#2f6b46"}>
        <circle cx={0} cy={-214} r={66} />
        <circle cx={-52} cy={-174} r={46} />
        <circle cx={54} cy={-178} r={48} />
      </g>
      <circle cx={-20} cy={-232} r={24} fill={dark ? "#26594a" : "#3d8256"} />
    </g>
  );
}

export function ForestScene(props: SceneProps) {
  const [mushroom = [], berries = [], apple = []] = TASKS.elves;
  return (
    <Frame world="elves" sparks="#e8ff9a" {...props}>
      <Sky id="wld-forest" top="#14324a" bottom="#8fbf8a" />
      <circle cx={930} cy={130} r={48} fill="#f6f2cf" />
      <circle cx={930} cy={130} r={80} fill="#f6f2cf" opacity={0.15} />
      <path d="M -20 520 L 140 360 L 300 510 L 470 330 L 660 520 L 830 380 L 1010 520 L 1120 420 L 1220 500 L 1220 640 L -20 640 Z" fill="#35605e" />
      {[60, 210, 380, 560, 750, 920, 1100].map((x, i) => (
        <Tree key={x} x={x} y={610} size={0.7 + (i % 3) * 0.12} dark />
      ))}
      <path d="M -20 610 C 200 570, 420 632, 640 600 S 1000 578, 1220 614 L 1220 800 L -20 800 Z" fill="#3f7548" />
      {/* domek na drzewie */}
      <Tree x={150} y={700} size={1.5} />
      <path d="M 92 500 h 116 v 8 h -116 Z M 112 500 v -56 h 76 v 56 Z" fill="#8a6038" />
      <path d="M 100 446 L 150 404 L 200 446 Z" fill="#b5613a" />
      <path className="wld-glow" d="M 140 500 v -28 q 10 -12 20 0 v 28 Z" fill="#ffd96a" />
      <Tree x={1070} y={708} size={1.35} />
      <Thing shapes={SHOTS.elves} x={0} y={380} size={2.2} anim="wld-across" dur={9} delay={-2} />
      <Thing shapes={apple} x={1040} y={470} size={1} anim="wld-bob" dur={3} color="#e0b04a" />
      <Thing shapes={apple} x={1110} y={500} size={0.85} anim="wld-bob" dur={3.6} delay={-1} color="#e0b04a" />
      <path d="M -20 700 C 220 672, 420 716, 660 694 S 1040 668, 1220 702 L 1220 800 L -20 800 Z" fill="#2f5c36" />
      <Thing shapes={mushroom} x={300} y={716} size={2} color="#f3e6cc" />
      <Thing shapes={mushroom} x={352} y={736} size={1.3} color="#f3e6cc" />
      <Thing shapes={mushroom} x={860} y={722} size={1.6} color="#f3e6cc" />
      {[470, 720, 980].map((x) => (
        <g key={x}>
          <path d={`M ${x - 46} 746 q 4 -46 46 -46 q 44 0 48 46 Z`} fill="#24482b" />
          <Thing shapes={berries} x={x} y={724} size={1.1} color="#8e3fa8" />
        </g>
      ))}
      {/* kosz zbieraczy */}
      <g transform="translate(590 752)">
        <Thing shapes={apple} x={-18} y={-30} size={0.9} color="#e0b04a" />
        <Thing shapes={mushroom} x={16} y={-32} size={0.9} color="#e0b04a" />
        <path d="M -44 -22 h 88 l -12 40 h -64 Z" fill="#a8743c" />
        <path d="M -40 -8 h 80 M -36 6 h 72" stroke="#7a5230" strokeWidth={5} />
        <path d="M -34 -22 C -30 -66, 30 -66, 34 -22" fill="none" stroke="#a8743c" strokeWidth={7} />
      </g>
    </Frame>
  );
}

export const WORLD_SCENES: Record<WorldId, (props: SceneProps) => ReactNode> = { volcano: VolcanoScene, space: SpaceScene, dungeon: DungeonScene, elves: ForestScene };
