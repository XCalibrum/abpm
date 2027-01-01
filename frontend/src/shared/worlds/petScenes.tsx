// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";
import { Shapes } from "./Mascot";
import { SHOTS, TASKS, type Shape } from "./mascots";
import { Frame, Sky, Thing, type SceneProps } from "./scenes";

/**
 * Tła stylów `cats` (salon wieczorem, koty gonią myszy) i `dogs` (podwórko w dzień, psy biegną za kością).
 * Biegacze są z profilu, przodem w prawo; łapy rusza klasa `wld-leg`, całość przesuwa `wld-across`.
 */

interface Fur {
  fur: string;
  edge: string;
  light: string;
}

function Legs({ fur, edge }: Fur) {
  return (
    <>
      {(
        [
          [-24, 8, "a"],
          [-14, 10, "b"],
          [18, 10, "a"],
          [28, 8, "b"],
        ] as const
      ).map(([x, y, side]) => (
        <g key={x} className={`wld-leg wld-leg-${side}`}>
          <path d={`M ${x} ${y} l -2 22 l 9 1`} fill="none" stroke={edge} strokeWidth={10} strokeLinecap="round" strokeLinejoin="round" />
          <path d={`M ${x} ${y} l -2 22 l 9 1`} fill="none" stroke={fur} strokeWidth={7} strokeLinecap="round" strokeLinejoin="round" />
        </g>
      ))}
    </>
  );
}

/** Biegnący kot: grunt w y = 34. */
function RunningCat({ fur, edge, light }: Fur) {
  return (
    <>
      <path d="M -32 -4 C -56 -6, -58 -34, -44 -42" fill="none" stroke={edge} strokeWidth={11} strokeLinecap="round" />
      <path d="M -32 -4 C -56 -6, -58 -34, -44 -42" fill="none" stroke={fur} strokeWidth={8} strokeLinecap="round" />
      <Legs fur={fur} edge={edge} light={light} />
      <ellipse cx={0} cy={2} rx={36} ry={17} fill={fur} stroke={edge} strokeWidth={1.6} />
      <path d="M -22 14 C -6 20, 14 20, 28 12 C 12 12, -8 12, -22 14 Z" fill={light} />
      <path d="M 26 -22 L 28 -40 L 40 -27 Z M 45 -27 L 57 -38 L 57 -19 Z" fill={fur} stroke={edge} strokeWidth={1.6} strokeLinejoin="round" />
      <circle cx={41} cy={-14} r={17} fill={fur} stroke={edge} strokeWidth={1.6} />
      <ellipse cx={52} cy={-8} rx={8} ry={6} fill={light} />
      <circle cx={47} cy={-19} r={2.8} fill="#17181f" />
      <circle cx={58} cy={-11} r={2} fill="#e86f80" />
      <path d="M 52 -8 l 18 -3 M 52 -5 l 17 3" stroke={light} strokeWidth={1.1} />
    </>
  );
}

/** Biegnący pies: zwisające ucho, pysk i język. */
function RunningDog({ fur, edge, light }: Fur) {
  return (
    <>
      <path d="M -34 -4 C -48 -12, -52 -24, -50 -36" fill="none" stroke={edge} strokeWidth={10} strokeLinecap="round" />
      <path d="M -34 -4 C -48 -12, -52 -24, -50 -36" fill="none" stroke={fur} strokeWidth={7} strokeLinecap="round" />
      <Legs fur={fur} edge={edge} light={light} />
      <ellipse cx={0} cy={1} rx={38} ry={19} fill={fur} stroke={edge} strokeWidth={1.6} />
      <path d="M -24 15 C -6 22, 16 21, 30 12 C 12 13, -8 13, -24 15 Z" fill={light} />
      <circle cx={38} cy={-18} r={18} fill={fur} stroke={edge} strokeWidth={1.6} />
      <path d="M 48 -22 C 66 -22, 72 -14, 68 -7 C 62 -2, 52 -4, 46 -8 Z" fill={light} stroke={edge} strokeWidth={1.4} />
      <path d="M 58 -5 C 60 4, 54 8, 50 -4 Z" fill="#ee7c88" />
      <circle cx={69} cy={-16} r={3.6} fill="#2a1c18" />
      <circle cx={45} cy={-24} r={2.8} fill="#17181f" />
      <path d="M 32 -34 C 18 -32, 16 -10, 24 -2 C 34 -2, 36 -20, 38 -30 Z" fill={edge} />
    </>
  );
}

/** Jeden gonitwy: `lag` to opóźnienie za uciekającym (w sekundach). */
function Runner({ y, size, dur, delay, lag = 0, children }: { y: number; size: number; dur: number; delay: number; lag?: number; children: ReactNode }) {
  return (
    <g transform={`translate(0 ${y})`}>
      <g className="wld-across" style={{ animationDuration: `${dur}s`, animationDelay: `${delay + lag}s` }}>
        <g transform={`scale(${size})`}>{children}</g>
      </g>
    </g>
  );
}

/* ---------- Koty: salon ---------- */

const CAT_RUNNERS: readonly Fur[] = [
  { fur: "#e8933f", edge: "#9c5a1c", light: "#fbe3bd" },
  { fur: "#4a4e5c", edge: "#262934", light: "#fafafa" },
  { fur: "#e9e6ef", edge: "#9a93ad", light: "#ffffff" },
];

/** Włóczka w kłębkach różnych kolorów. */
const recolor = (shapes: readonly Shape[], color: string): readonly Shape[] => shapes.map(([d, fill, stroke, width, opacity]) => [d, fill ? color : null, stroke ? "#00000055" : null, width, opacity]);

export function RoomScene(props: SceneProps) {
  const [grey = [], brown = [], white = []] = TASKS.cats;
  const [ginger, tux, persian] = CAT_RUNNERS;
  return (
    <Frame world="cats" {...props}>
      <Sky id="wld-room" top="#3a2436" bottom="#7a4a48" />
      {/* tapeta w pasy i lamperia */}
      <path d={Array.from({ length: 20 }, (_, i) => `M ${i * 64 + 8} 0 h 22 v 560 h -22 Z`).join(" ")} fill="#fff" opacity={0.035} />
      <path d="M -20 560 H 1220 V 640 H -20 Z" fill="#5a3830" />
      <path d="M -20 556 H 1220 V 568 H -20 Z" fill="#8a5c44" />
      {/* okno z wieczorem i zasłonami */}
      <g>
        <path d="M 760 150 h 240 v 260 h -240 Z" fill="#1d2a55" stroke="#e9d8bd" strokeWidth={14} />
        <path d="M 880 150 v 260 M 760 280 h 240" stroke="#e9d8bd" strokeWidth={8} />
        <circle cx={938} cy={212} r={28} fill="#f6f2cf" />
        <circle cx={928} cy={206} r={24} fill="#1d2a55" />
        <g fill="#fff">
          <circle cx={800} cy={190} r={2.4} />
          <circle cx={846} cy={240} r={1.8} />
          <circle cx={806} cy={340} r={2} />
          <circle cx={960} cy={330} r={2.4} />
        </g>
        <path d="M 726 132 h 308 v 12 h -308 Z" fill="#6a4528" />
        <path d="M 738 144 C 790 150, 790 270, 746 300 C 770 340, 776 400, 764 440 L 726 440 L 726 144 Z M 1022 144 C 970 150, 970 270, 1014 300 C 990 340, 984 400, 996 440 L 1034 440 L 1034 144 Z" fill="#b5473a" />
      </g>
      {/* półka z książkami i obrazek */}
      <g>
        <path d="M 196 300 h 190 v 10 h -190 Z" fill="#8a5c44" />
        {(
          [
            [208, 52, "#c9822f"],
            [228, 60, "#3f8a6c"],
            [248, 46, "#b5473a"],
            [268, 56, "#2f6f9f"],
            [300, 40, "#e0b04a"],
          ] as const
        ).map(([x, h, color]) => (
          <path key={x} d={`M ${x} ${300 - h} h 16 v ${h} h -16 Z`} fill={color} />
        ))}
        <path d="M 340 300 q -8 -34 16 -34 q 24 0 16 34 Z" fill="#b5613a" />
        <path d="M 356 268 C 340 244, 334 238, 326 240 C 332 256, 344 266, 356 268 C 358 240, 366 228, 378 228 C 378 248, 368 262, 356 268 Z" fill="#5f9a5a" />
        <path d="M 440 190 h 110 v 90 h -110 Z" fill="#f3e6cc" stroke="#c9a05a" strokeWidth={10} />
        <g transform="translate(495 236) scale(1.7)">
          <Shapes shapes={white} color="#2f6f9f" />
        </g>
      </g>
      {/* kominek */}
      <g transform="translate(540 380)">
        <path d="M 0 0 h 190 v 22 h -190 Z" fill="#c9b9a6" />
        <path d="M 14 22 h 162 v 238 h -162 Z" fill="#9a6a5a" />
        <path d="M 40 260 v -130 q 55 -70 110 0 v 130 Z" fill="#241419" />
        <ellipse className="wld-glow" cx={95} cy={230} rx={70} ry={44} fill="#ff8a2a" opacity={0.3} />
        <path className="wld-flicker" d="M 95 150 C 124 184, 130 214, 112 244 L 72 244 C 58 220, 66 200, 78 192 C 80 206, 86 206, 88 200 C 82 178, 88 164, 95 150 Z" fill="#ff8a2a" />
        <path className="wld-flicker" d="M 96 196 C 110 214, 110 230, 102 244 L 84 244 C 76 230, 82 220, 96 196 Z" fill="#ffd34d" />
        <path d="M 50 244 h 92 l -8 14 h -76 Z" fill="#6a4528" />
        <path d="M 30 -46 h 18 v 46 h -18 Z M 142 -30 h 16 v 30 h -16 Z" fill="#f3e6cc" />
        <circle className="wld-glow" cx={39} cy={-54} r={8} fill="#ffd34d" />
        <circle className="wld-glow" cx={150} cy={-38} r={7} fill="#ffd34d" />
      </g>
      {/* podłoga z desek i dywan */}
      <path d="M -20 640 H 1220 V 820 H -20 Z" fill="#8a5a34" />
      <path d="M -20 680 H 1220 M -20 724 H 1220 M -20 772 H 1220 M 120 640 v 40 M 520 640 v 40 M 900 640 v 40 M 300 680 v 44 M 760 680 v 44 M 1080 680 v 44 M 180 724 v 48 M 640 724 v 48 M 980 724 v 48" stroke="#6a4124" strokeWidth={3} />
      <ellipse cx={600} cy={724} rx={330} ry={58} fill="#b5473a" />
      <ellipse cx={600} cy={724} rx={280} ry={44} fill="none" stroke="#f3d9a0" strokeWidth={8} strokeDasharray="26 18" />
      {/* fotel */}
      <g transform="translate(236 470)">
        <path d="M 20 30 C 20 -20, 170 -20, 170 30 L 170 130 L 20 130 Z" fill="#3f7a78" />
        <path d="M 0 70 C 0 44, 44 44, 44 70 L 44 174 L 0 174 Z M 146 70 C 146 44, 190 44, 190 70 L 190 174 L 146 174 Z" fill="#356866" />
        <path d="M 44 112 h 102 v 50 h -102 Z" fill="#4a8c8a" />
        <path d="M 12 174 h 14 v 18 h -14 Z M 164 174 h 14 v 18 h -14 Z" fill="#5a3f2c" />
        <path d="M 66 60 h 58 v 54 h -58 Z" fill="#e0b04a" />
      </g>
      {/* lampa stojąca i drapak */}
      <g>
        <ellipse className="wld-glow" cx={1110} cy={400} rx={110} ry={90} fill="#ffd98a" opacity={0.18} />
        <path d="M 1106 400 h 8 v 240 h -8 Z M 1080 640 h 60 v 12 h -60 Z" fill="#4a3528" />
        <path d="M 1076 340 h 68 l 24 66 h -116 Z" fill="#f3d9a0" />
        <path d="M 112 520 h 26 v 130 h -26 Z M 60 420 h 24 v 230 h -24 Z" fill="#c9a571" />
        <path d="M 112 540 l 26 10 m -26 14 l 26 10 m -26 14 l 26 10 M 60 450 l 24 10 m -24 30 l 24 10 m -24 30 l 24 10" stroke="#9c7a48" strokeWidth={3} />
        <path d="M 30 406 h 88 v 18 h -88 Z M 92 506 h 76 v 18 h -76 Z M 30 640 h 140 v 18 h -140 Z" fill="#7a4fa0" />
      </g>
      {/* mysia norka */}
      <path d="M 452 640 v -26 q 22 -34 44 0 v 26 Z" fill="#1c1014" />
      {([[420, 756, "#3f8a6c", 2.2], [846, 700, "#7a4fa0", 1.6], [1040, 752, "#2f6f9f", 2]] as const).map(([x, y, color, size]) => (
        <Thing key={x} shapes={recolor(SHOTS.cats, color)} x={x} y={y} size={size} />
      ))}
      {/* gonitwa: mysz ucieka, kot biegnie za nią */}
      <Runner y={668} size={1.7} dur={15} delay={-7}>
        <Shapes shapes={grey} color="#d9538a" />
      </Runner>
      <Runner y={636} size={1.35} dur={15} delay={-7} lag={1.9}>
        <RunningCat {...(ginger as Fur)} />
      </Runner>
      <Runner y={766} size={1.3} dur={21} delay={-16}>
        <Shapes shapes={brown} color="#3f8a6c" />
      </Runner>
      <Runner y={738} size={1.05} dur={21} delay={-16} lag={2.4}>
        <RunningCat {...(tux as Fur)} />
      </Runner>
      <Runner y={604} size={0.75} dur={26} delay={-3}>
        <Shapes shapes={white} color="#e0b04a" />
      </Runner>
      <Runner y={590} size={0.75} dur={26} delay={-3} lag={3}>
        <RunningCat {...(persian as Fur)} />
      </Runner>
    </Frame>
  );
}

/* ---------- Psy: podwórko ---------- */

const DOG_RUNNERS: readonly Fur[] = [
  { fur: "#e8b86a", edge: "#9c7030", light: "#f8e2b4" },
  { fur: "#a3552a", edge: "#5e2a10", light: "#d98e52" },
  { fur: "#fbfbf8", edge: "#2b2d36", light: "#ffffff" },
];

function Cloud({ x, y, size, dur }: { x: number; y: number; size: number; dur: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <g className="wld-bob" style={{ animationDuration: `${dur}s` }} fill="#fff" opacity={0.9}>
        <circle cx={0} cy={0} r={34} />
        <circle cx={40} cy={-16} r={44} />
        <circle cx={86} cy={2} r={32} />
        <path d="M 0 0 h 86 v 34 h -86 Z" />
      </g>
    </g>
  );
}

export function YardScene(props: SceneProps) {
  const [bone = [], ham = [], biscuit = []] = TASKS.dogs;
  const [lab, doxie, dalmatian] = DOG_RUNNERS;
  return (
    <Frame world="dogs" {...props}>
      <Sky id="wld-yard" top="#8fd0f4" bottom="#e4f5fd" />
      <circle cx={960} cy={120} r={52} fill="#ffdd55" />
      <circle className="wld-glow" cx={960} cy={120} r={80} fill="#ffdd55" opacity={0.3} />
      <Cloud x={230} y={150} size={1} dur={9} />
      <Cloud x={620} y={90} size={0.7} dur={11} />
      <Cloud x={1070} y={260} size={0.8} dur={10} />
      {/* wzgórza i drzewa */}
      <path d="M -20 560 C 160 450, 380 470, 560 540 S 960 450, 1220 530 L 1220 660 L -20 660 Z" fill="#a8d68a" />
      {([[250, 556, 1], [1020, 548, 1.2]] as const).map(([x, y, s]) => (
        <g key={x} transform={`translate(${x} ${y}) scale(${s})`}>
          <path d="M -10 60 L -7 -30 L 9 -30 L 12 60 Z" fill="#7a5230" />
          <g className="wld-sway" fill="#4f9a52">
            <circle cx={0} cy={-70} r={52} />
            <circle cx={-36} cy={-36} r={36} />
            <circle cx={38} cy={-40} r={38} />
          </g>
          <g fill="#e0553a">
            <circle cx={-22} cy={-66} r={7} />
            <circle cx={24} cy={-86} r={7} />
            <circle cx={30} cy={-40} r={7} />
          </g>
        </g>
      ))}
      {/* dom w głębi */}
      <g transform="translate(440 400)">
        <path d="M 0 80 h 250 v 160 h -250 Z" fill="#f6e7c8" />
        <path d="M -22 86 L 125 -6 L 272 86 Z" fill="#c4503f" />
        <path d="M 190 10 h 30 v 50 h -30 Z" fill="#a8432f" />
        <path d="M 102 150 h 48 v 90 h -48 Z" fill="#8a5a30" />
        <circle cx={140} cy={197} r={4} fill="#e0b04a" />
        <path d="M 26 118 h 50 v 46 h -50 Z M 176 118 h 50 v 46 h -50 Z" fill="#8fd0f4" stroke="#fff" strokeWidth={6} />
        <path d="M 51 118 v 46 M 26 141 h 50 M 201 118 v 46 M 176 141 h 50" stroke="#fff" strokeWidth={4} />
      </g>
      {/* płot */}
      <g fill="#fbf6ea" stroke="#c9b99a" strokeWidth={2}>
        {Array.from({ length: 31 }, (_, i) => (
          <path key={i} d={`M ${i * 40 - 14} 646 v -66 l 11 -13 l 11 13 v 66 Z`} />
        ))}
        <path d="M -20 592 h 1240 v 11 h -1240 Z M -20 622 h 1240 v 11 h -1240 Z" />
      </g>
      {/* trawnik i ścieżka */}
      <path d="M -20 636 C 240 620, 520 650, 760 632 S 1080 624, 1220 640 L 1220 820 L -20 820 Z" fill="#6fae4a" />
      <path d="M 560 636 C 540 690, 470 740, 420 820 L 560 820 C 576 740, 604 690, 606 636 Z" fill="#dcc08a" />
      <path d="M -20 730 C 220 712, 460 746, 700 726 S 1060 714, 1220 734 L 1220 820 L -20 820 Z" fill="#5f9c40" opacity={0.6} />
      {/* buda i miska */}
      <g transform="translate(800 560)">
        <path d="M 0 60 h 150 v 110 h -150 Z" fill="#c98a4a" />
        <path d="M -18 66 L 75 -4 L 168 66 Z" fill="#a8432f" />
        <path d="M 42 170 v -54 q 33 -44 66 0 v 54 Z" fill="#3f2a1a" />
        <path d="M 58 66 h 34 v 14 h -34 Z" fill="#f6e7c8" />
        <path d="M -78 150 h 62 l -9 24 h -44 Z" fill="#d94f3d" />
        <g transform="translate(-47 146) scale(0.8)">
          <Shapes shapes={biscuit} color="#8f5a22" />
        </g>
      </g>
      {/* kość zakopana do połowy, kwiaty */}
      <Thing shapes={bone} x={300} y={690} size={1.5} color="#a59a7c" turn={-40} />
      <ellipse cx={292} cy={704} rx={34} ry={10} fill="#8a6038" />
      <Thing shapes={ham} x={1010} y={760} size={1.5} color="#86392c" turn={14} />
      {([[90, 700, "#fff"], [170, 770, "#ffd34d"], [350, 752, "#f29ac0"], [690, 780, "#fff"], [880, 764, "#ffd34d"], [1150, 704, "#f29ac0"]] as const).map(([x, y, color]) => (
        <g key={x} transform={`translate(${x} ${y})`}>
          <path d="M 0 0 v 18" stroke="#3f7a2c" strokeWidth={3} />
          <g fill={color}>
            <circle cx={0} cy={-7} r={6} />
            <circle cx={7} cy={0} r={6} />
            <circle cx={0} cy={7} r={6} />
            <circle cx={-7} cy={0} r={6} />
          </g>
          <circle r={4} fill="#e0a020" />
        </g>
      ))}
      {/* gonitwa: kość leci i odbija się, psy biegną za nią */}
      <Runner y={652} size={1.9} dur={14} delay={-7}>
        <g className="wld-toss">
          <Shapes shapes={bone} color="#c98a4a" />
        </g>
      </Runner>
      <Runner y={640} size={1.4} dur={14} delay={-7} lag={2}>
        <RunningDog {...(lab as Fur)} />
      </Runner>
      <Runner y={668} size={1} dur={14} delay={-7} lag={3.4}>
        <RunningDog {...(doxie as Fur)} />
      </Runner>
      <Runner y={732} size={1.4} dur={20} delay={-15}>
        <g className="wld-toss">
          <Shapes shapes={ham} color="#86392c" />
        </g>
      </Runner>
      <Runner y={736} size={1.15} dur={20} delay={-15} lag={2.4}>
        <RunningDog {...(dalmatian as Fur)} />
      </Runner>
    </Frame>
  );
}
