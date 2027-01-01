// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Rysunek SVG wykresów w stylach graficznych. Kolor zawsze przychodzi z definicji wykresu, styl zmienia kształt:
 * aurora (zaokrąglone słupki, płynna linia z poświatą), szkic (ołówek i kreskowanie), neon (diody), gazeta (rycina),
 * bryły (miękka plastelina).
 */
import type { PageLook } from "@/shared/pageLooks";

export type Styled = Exclude<PageLook, "plain">;
type Pt = readonly [number, number];

const soft = (color: string, percent: number) => `color-mix(in srgb, ${color} ${percent}%, transparent)`;
const SMOOTH: readonly Styled[] = ["aurora", "blocks"];
/** część miejsca grupy zajęta przez kolumny */
export const COLUMN_SHARE: Record<Styled, number> = { aurora: 0.46, sketch: 0.62, neon: 0.5, gazette: 0.56, blocks: 0.6 };
export const MAX_COLUMN = 64;

/** Wzory wykresu: `c` wypełnienie kolumny, `a` wypełnienie pod linią, `over` nakładka, `wobble` drżenie ołówka. */
export function MarkDefs({ look, uid, colors, width, height }: { look: Styled; uid: string; colors: string[]; width: number; height: number }) {
  const small = width <= 100;
  const step = small ? 2.4 : 6;
  return (
    <defs>
      {colors.map((color, i) => (
        <g key={color}>
          {look === "aurora" && (
            <linearGradient id={`${uid}-c${i}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" style={{ stopColor: color }} />
              <stop offset="1" style={{ stopColor: color }} stopOpacity="0.3" />
            </linearGradient>
          )}
          {(look === "sketch" || look === "gazette") && (
            <pattern id={`${uid}-c${i}`} patternUnits="userSpaceOnUse" width={look === "gazette" ? 4 : step} height={look === "gazette" ? 4 : step} patternTransform={look === "gazette" ? "rotate(45)" : "rotate(-52)"}>
              <line x1="0" y1="0" x2="0" y2="10" style={{ stroke: color }} strokeWidth={look === "gazette" ? 2.2 : small ? 1.6 : 3} />
            </pattern>
          )}
          <linearGradient id={`${uid}-a${i}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: color }} stopOpacity={look === "blocks" ? 0.28 : 0.38} />
            <stop offset="1" style={{ stopColor: color }} stopOpacity="0" />
          </linearGradient>
        </g>
      ))}
      {look === "neon" && (
        <pattern id={`${uid}-over`} patternUnits="userSpaceOnUse" width="10" height="7">
          <rect width="10" height="2.5" fill="rgb(var(--surface))" />
        </pattern>
      )}
      {look === "blocks" && (
        <linearGradient id={`${uid}-over`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#fff" stopOpacity="0.38" />
          <stop offset="0.45" stopColor="#fff" stopOpacity="0.06" />
          <stop offset="1" stopColor="#000" stopOpacity="0.1" />
        </linearGradient>
      )}
      {look === "sketch" && (
        <filter id={`${uid}-wobble`} filterUnits="userSpaceOnUse" x="-10" y="-10" width={width + 20} height={height + 20}>
          <feTurbulence type="fractalNoise" baseFrequency={small ? 0.07 : 0.022} numOctaves="2" seed="4" />
          <feDisplacementMap in="SourceGraphic" scale={small ? 2 : 6} xChannelSelector="R" yChannelSelector="G" />
        </filter>
      )}
    </defs>
  );
}

/** Kolumna. `rest`: nie jest najwyższa w wykresie jednej serii, więc ustępuje pierwszeństwa. */
export function LookColumn({ look, uid, index, color, x, y, w, h, top, rest, title, delay }: { look: Styled; uid: string; index: number; color: string; x: number; y: number; w: number; h: number; /** wolna górna krawędź (nie środek stosu) */ top: boolean; rest: boolean; title: string; delay: number }) {
  const r = top ? Math.min(w / 2, h, look === "aurora" ? 14 : look === "blocks" ? 16 : 0) : 0;
  const d = `M ${x} ${y + h} V ${y + r} Q ${x} ${y} ${x + r} ${y} H ${x + w - r} Q ${x + w} ${y} ${x + w} ${y + r} V ${y + h} Z`;
  const url = `url(#${uid}-c${index})`;
  const wobble = look === "sketch" ? `url(#${uid}-wobble)` : undefined;
  const shadow = look === "neon" ? `drop-shadow(0 0 6px ${soft(color, 75)})` : look === "blocks" ? `drop-shadow(0 5px 6px ${soft(color, 35)})` : undefined;
  return (
    <g className="xc-grow" style={{ animationDelay: `${delay}ms`, filter: shadow }}>
      <path d={d} fill={look === "aurora" || look === "sketch" || (look === "gazette" && rest) ? url : color} opacity={look === "aurora" && rest ? 0.6 : 1} stroke={look === "sketch" || look === "gazette" ? color : undefined} strokeWidth={look === "sketch" ? 2 : 1} filter={wobble}>
        <title>{title}</title>
      </path>
      {look === "sketch" && <path aria-hidden d={d} fill="none" stroke={color} strokeWidth="1" opacity="0.6" transform="translate(2 -2)" filter={wobble} pointerEvents="none" />}
      {(look === "neon" || look === "blocks") && <path aria-hidden d={d} fill={`url(#${uid}-over)`} pointerEvents="none" />}
    </g>
  );
}

/** Łamana przez punkty, a płynna z poziomymi stycznymi (bez wybiegania poza wartości). */
export function smoothPath(points: readonly Pt[], smooth: boolean): string {
  return points
    .map(([x, y], i) => {
      const before = points[i - 1];
      if (!before) return `M ${x} ${y}`;
      if (!smooth) return `L ${x} ${y}`;
      const mid = (before[0] + x) / 2;
      return `C ${mid} ${before[1]} ${mid} ${y} ${x} ${y}`;
    })
    .join(" ");
}

const LINE_WIDTH: Record<Styled, number> = { aurora: 3, sketch: 2.2, neon: 3.5, gazette: 2, blocks: 6 };

/** Linia (albo obszar) jednej serii z punktami. `base` to dolna krawędź obszaru, od lewej. */
export function LookLine({ look, uid, index, color, pts, base, area, titles }: { look: Styled; uid: string; index: number; color: string; pts: Pt[]; base: Pt[]; area: boolean; titles: string[] }) {
  const smooth = SMOOTH.includes(look);
  const line = smoothPath(pts, smooth);
  const fill = `${line} L ${smoothPath([...base].reverse(), smooth).slice(2)} Z`;
  const wobble = look === "sketch" ? `url(#${uid}-wobble)` : undefined;
  const last = pts.length - 1;
  const dense = pts.length > 30;
  return (
    <g>
      {(area || look === "aurora") && <path className="xc-fade" d={fill} fill={`url(#${uid}-${look === "sketch" || look === "gazette" ? "c" : "a"}${index})`} opacity={look === "sketch" || look === "gazette" ? 0.35 : area ? 1 : 0.45} filter={wobble} />}
      <g style={{ filter: look === "neon" ? `drop-shadow(0 0 6px ${color})` : look === "blocks" ? `drop-shadow(0 6px 5px ${soft(color, 35)})` : look === "aurora" ? `drop-shadow(0 6px 8px ${soft(color, 35)})` : undefined }}>
        <path className="xc-draw" pathLength={1} d={line} fill="none" stroke={color} strokeWidth={LINE_WIDTH[look]} strokeLinejoin="round" strokeLinecap="round" filter={wobble} />
      </g>
      {look === "neon" && <path aria-hidden className="xc-draw" pathLength={1} d={line} fill="none" stroke="#fff" strokeOpacity="0.85" strokeWidth="1" strokeLinejoin="round" />}
      {look === "sketch" && <path aria-hidden d={line} fill="none" stroke={color} strokeWidth="1" opacity="0.6" transform="translate(1 3)" filter={wobble} />}
      {look === "aurora" && pts[last] && <circle aria-hidden className="xc-pulse" cx={pts[last][0]} cy={pts[last][1]} r="10" fill={color} opacity="0.22" />}
      {pts.map(([x, y], i) => (
        <g key={i} className="xc-dot">
          {look === "sketch" ? (
            <path d={`M ${x - 4} ${y - 4} l 8 8 M ${x + 4} ${y - 4} l -8 8`} stroke={color} strokeWidth="2.2" strokeLinecap="round" />
          ) : look === "gazette" ? (
            <circle cx={x} cy={y} r={dense ? 1.5 : i === last ? 4.5 : 3} fill={i === last ? color : "rgb(var(--surface))"} stroke={color} strokeWidth="1.5" />
          ) : look === "blocks" ? (
            <circle cx={x} cy={y} r={dense ? 1 : 2.2} fill="#fff" />
          ) : look === "neon" ? (
            <circle cx={x} cy={y} r={dense ? 1.5 : 3} fill="#fff" stroke={color} strokeWidth="1.5" />
          ) : (
            <circle cx={x} cy={y} r={i === last ? 5 : dense ? 0 : 3} fill={i === last ? color : "rgb(var(--surface))"} stroke={i === last ? "rgb(var(--surface))" : color} strokeWidth="2" />
          )}
          {/* większe pole dla myszy */}
          <circle cx={x} cy={y} r="9" fill="transparent">
            <title>{titles[i]}</title>
          </circle>
        </g>
      ))}
    </g>
  );
}

export interface Slice {
  color: string;
  /** początek i udział w całości (0 do 1) */
  from: number;
  part: number;
  title: string;
}

const RING: Record<Styled, { r: number; width: number; round: boolean }> = {
  aurora: { r: 42, width: 8, round: true },
  sketch: { r: 38, width: 15, round: false },
  neon: { r: 41, width: 6, round: false },
  gazette: { r: 39, width: 14, round: false },
  blocks: { r: 39, width: 14, round: true },
};

/** Pierścień z łuków (środek jest przezroczysty) albo koło, czyli łuk o grubości promienia. */
export function LookPie({ look, uid, colors, slices, donut }: { look: Styled; uid: string; colors: string[]; slices: Slice[]; donut: boolean }) {
  const { r, width, round } = donut ? RING[look] : { r: 22.5, width: 45, round: false };
  const length = 2 * Math.PI * r;
  const gap = slices.length > 1 ? ((round ? width / 2 : 0) + (donut ? 0.8 : 0.25)) / length : 0;
  const wobble = look === "sketch" ? `url(#${uid}-wobble)` : undefined;
  return (
    <g className="xc-fade">
      {donut && (look === "aurora" || look === "blocks") && <circle cx="50" cy="50" r={r} fill="none" stroke="rgb(var(--text))" strokeOpacity="0.06" strokeWidth={width} />}
      {donut && look === "neon" && <circle cx="50" cy="50" r="33" fill="none" stroke="rgb(var(--accent))" strokeOpacity="0.5" strokeWidth="0.8" strokeDasharray="0.8 2.4" />}
      {donut && look === "gazette" && <circle cx="50" cy="50" r="29" fill="none" stroke="rgb(var(--text))" strokeWidth="0.5" />}
      {slices.map((s, i) => {
        const len = Math.max(0.0005, s.part - 2 * gap);
        const start = s.part > 2 * gap ? s.from + gap : s.from + s.part / 2;
        const arc = { cx: 50, cy: 50, fill: "none", pathLength: 1, strokeDasharray: `${len} ${1 - len}`, strokeDashoffset: -start, transform: "rotate(-90 50 50)", strokeLinecap: round ? ("round" as const) : undefined };
        // gazeta: co drugi wycinek jako rycina, więc rozróżnia je też druk bez koloru
        const drawn = look === "sketch" || (look === "gazette" && i % 2 === 1);
        return (
          <g key={i} style={{ filter: look === "neon" ? `drop-shadow(0 0 2.5px ${s.color})` : look === "blocks" ? `drop-shadow(0 2px 2px ${soft(s.color, 35)})` : undefined }}>
            <circle {...arc} r={r} strokeWidth={width} stroke={drawn ? `url(#${uid}-c${colors.indexOf(s.color)})` : s.color} filter={wobble}>
              <title>{s.title}</title>
            </circle>
            {drawn && <circle {...arc} aria-hidden r={r + width / 2 - 0.5} strokeWidth="1" stroke={s.color} filter={wobble} />}
            {drawn && donut && <circle {...arc} aria-hidden r={r - width / 2 + 0.5} strokeWidth="1" stroke={s.color} filter={wobble} />}
            {look === "blocks" && donut && <circle {...arc} aria-hidden r={r + 3} strokeWidth="2" stroke="#fff" strokeOpacity="0.35" />}
          </g>
        );
      })}
    </g>
  );
}
