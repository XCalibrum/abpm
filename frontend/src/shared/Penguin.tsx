// SPDX-License-Identifier: LicenseRef-ABPM
import { useId, type ReactNode } from "react";
import { cn } from "./cn";
import { photoUrl, usePhoto } from "./look";

/**
 * Pingwin stylu `penguins`. Rysunek leży w tych samych współrzędnych co ośmiornica agenta (oczy w (67,56) i (93,56),
 * głowa w x 40..120), więc korona, okulary, czapki i dodatki sezonowe pasują bez przeliczania. Kolor agenta nosi
 * szalik. Tylko ozdoba (aria-hidden).
 */
export type PenguinMood = "idle" | "look-down" | "shy" | "oops" | "happy" | "busy";

const BODY = "M 80 8 C 108 8, 119 30, 119 56 C 119 72, 122 80, 130 96 C 138 112, 138 140, 126 156 C 114 171, 46 171, 34 156 C 22 140, 22 112, 30 96 C 38 80, 41 72, 41 56 C 41 30, 52 8, 80 8 Z";
/** Biała twarz i brzuch jednym kształtem: dwa łuki nad oczami schodzą się między nimi. */
const BELLY = "M 80 44 C 74 32, 52 34, 52 56 C 52 68, 56 76, 52 90 C 44 104, 40 120, 44 138 C 50 160, 110 160, 116 138 C 120 120, 116 104, 108 90 C 104 76, 108 68, 108 56 C 108 34, 86 32, 80 44 Z";
const FLIPPER_L = "M 36 90 C 20 100, 8 122, 10 138 C 11 146, 20 144, 26 136 C 34 126, 40 112, 42 98 Z";
const FLIPPER_R = "M 124 90 C 140 100, 152 122, 150 138 C 149 146, 140 144, 134 136 C 126 126, 120 112, 118 98 Z";

export interface PenguinProps {
  /** kolor szalika (`#rrggbb` albo `rgb(...)`) */
  color: string;
  mood?: PenguinMood;
  /** przesunięcie źrenic (śledzenie kursora) */
  gaze?: { x: number; y: number };
  /** własne oczy (gwiazdki, powieki) rysowane na białkach; `hidePupils` chowa źrenice */
  eyes?: ReactNode;
  hidePupils?: boolean;
  /** czas jednego machnięcia skrzydeł w sekundach; brak = spokojnie */
  flapSec?: number;
  /** drobne ruchy wyłączone (np. wiele pingwinów na jednej scenie) */
  still?: boolean;
  /** widoczny zakres rysunku; domyślnie cały pingwin z miejscem na dodatki nad głową */
  viewBox?: string;
  /** położenie, gdy pingwin jest zagnieżdżony w innym rysunku (w jego jednostkach) */
  box?: { x: number; y: number; width: number; height: number };
  className?: string;
  /** dodatki na pingwinie (korona, czapka, przedmioty w skrzydłach) */
  children?: ReactNode;
  "data-testid"?: string;
}

export function Penguin({ color, mood = "idle", gaze, eyes, hidePupils = false, flapSec, still = false, viewBox = "0 -30 160 210", box, className, children, ...rest }: PenguinProps) {
  const id = useId().replace(/:/g, "");
  const eye = mood === "look-down" ? { x: 0, y: 3 } : mood === "happy" ? { x: 0, y: -1 } : (gaze ?? { x: 0, y: 0 });
  const flap = flapSec ?? (mood === "busy" ? 0.45 : mood === "happy" ? 0.7 : undefined);
  const move = still ? "" : "peng-";
  if (usePhoto()) {
    const pose = mood === "shy" ? "shy" : mood === "happy" ? "happy" : "idle";
    return (
      <svg viewBox={viewBox} {...box} aria-hidden className={cn("peng select-none overflow-visible", className)} data-mood={mood} data-penguin="photo" {...rest}>
        <ellipse cx={80} cy={170} rx={44} ry={5} fill="#0b2a45" opacity={0.22} />
        <g className={move ? `${move}bounce` : undefined}>
          <g className={mood === "oops" && !still ? "peng-no" : undefined}>
            {/* kadr zdjęć: stopy w y=172, czubek głowy w y=8, jak w rysunku */}
            <image href={photoUrl(pose, "penguins")} x={-14.2} y={-7.6} width={188.4} height={188.4} />
            <g data-testid="penguin-scarf" transform="translate(80 45) scale(0.6) translate(-80 -90)">
              <path d="M 49 84 Q 80 98, 111 84 L 114 93 Q 80 110, 46 93 Z" fill={color} />
              <path d="M 96 97 L 108 94 L 112 124 L 100 127 Z" fill={color} />
            </g>
            {/* dodatki rysowane pod oczy rysunku (y=56) przesunięte na oczy ze zdjęcia */}
            {children && <g transform="translate(80 29) scale(0.6) translate(-80 -56)">{children}</g>}
          </g>
        </g>
      </svg>
    );
  }
  return (
    <svg viewBox={viewBox} {...box} aria-hidden className={cn("peng select-none overflow-visible", className)} data-mood={mood} data-penguin="" {...rest}>
      <defs>
        <linearGradient id={`${id}-coat`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3b4a68" />
          <stop offset="1" stopColor="#141b2b" />
        </linearGradient>
        <linearGradient id={`${id}-belly`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0.5" stopColor="#ffffff" />
          <stop offset="1" stopColor="#dbe7f3" />
        </linearGradient>
      </defs>
      <ellipse cx={80} cy={170} rx={50} ry={6} fill="#0b2a45" opacity={0.18} />
      <g className={move ? `${move}bounce` : undefined}>
        <g fill="#f59f1b" stroke="#b96d00" strokeWidth={1.4} strokeLinejoin="round">
          <path d="M 62 160 C 48 160, 36 168, 40 172 C 46 176, 66 174, 72 168 C 72 162, 68 160, 62 160 Z" />
          <path d="M 98 160 C 112 160, 124 168, 120 172 C 114 176, 94 174, 88 168 C 88 162, 92 160, 98 160 Z" />
        </g>
        <path d={BODY} fill={`url(#${id}-coat)`} stroke="#8fa6c9" strokeOpacity={0.55} strokeWidth={1.4} />
        <path d={BELLY} fill={`url(#${id}-belly)`} />
        <g style={flap ? { animationDuration: `${flap}s` } : undefined} className={move ? `${move}flap-l` : undefined}>
          {mood !== "shy" && <path d={FLIPPER_L} fill={`url(#${id}-coat)`} stroke="#8fa6c9" strokeOpacity={0.55} strokeWidth={1.2} />}
        </g>
        <g style={flap ? { animationDuration: `${flap}s` } : undefined} className={move ? `${move}flap-r` : undefined}>
          {mood !== "shy" && <path d={FLIPPER_R} fill={`url(#${id}-coat)`} stroke="#8fa6c9" strokeOpacity={0.55} strokeWidth={1.2} />}
        </g>
        <g className={mood === "oops" && !still ? "peng-no" : undefined}>
          <g className={move ? `${move}blink` : undefined}>
            <circle cx={67} cy={56} r={7.5} fill="#fff" stroke="#c3d2e4" strokeWidth={1} />
            <circle cx={93} cy={56} r={7.5} fill="#fff" stroke="#c3d2e4" strokeWidth={1} />
            {!hidePupils && (
              <g style={{ transform: `translate(${eye.x}px, ${eye.y}px)`, transition: "transform 120ms ease-out" }}>
                {[67, 93].map((cx) => (
                  <g key={cx}>
                    <circle cx={cx} cy={56.5} r={4.2} fill="#10131c" />
                    <circle cx={cx + 1.4} cy={55} r={1.4} fill="#fff" />
                  </g>
                ))}
              </g>
            )}
            {eyes}
          </g>
          <ellipse cx={58} cy={68} rx={5} ry={3} fill="#ff8fa3" opacity={0.4} />
          <ellipse cx={102} cy={68} rx={5} ry={3} fill="#ff8fa3" opacity={0.4} />
          {mood === "happy" || mood === "oops" ? (
            <g stroke="#b96d00" strokeWidth={1.3} strokeLinejoin="round">
              <path d="M 68 68 Q 80 60, 92 68 L 80 72 Z" fill="#fbb03b" />
              <path d="M 71 73 Q 80 86, 89 73 Q 80 75, 71 73 Z" fill="#e8860c" />
            </g>
          ) : (
            <path d="M 68 69 Q 80 61, 92 69 Q 84 80, 80 81 Q 76 80, 68 69 Z" fill="#fbb03b" stroke="#b96d00" strokeWidth={1.3} strokeLinejoin="round" />
          )}
        </g>
        {/* szalik w kolorze agenta */}
        <g data-testid="penguin-scarf">
          <path d="M 49 84 Q 80 98, 111 84 L 114 93 Q 80 110, 46 93 Z" fill={color} />
          <path d="M 96 97 L 108 94 L 112 124 L 100 127 Z" fill={color} />
          <path d="M 49 84 Q 80 98, 111 84 M 101 121 L 111 119" fill="none" stroke="#fff" strokeOpacity={0.45} strokeWidth={2} />
        </g>
        {mood === "shy" && (
          <g fill={`url(#${id}-coat)`} stroke="#8fa6c9" strokeOpacity={0.7} strokeWidth={1.4} data-testid="penguin-hands">
            <path d="M 40 100 C 34 74, 46 50, 66 46 C 80 46, 82 62, 70 66 C 58 70, 52 86, 50 104 Z" />
            <path d="M 120 100 C 126 74, 114 50, 94 46 C 80 46, 78 62, 90 66 C 102 70, 108 86, 110 104 Z" />
          </g>
        )}
        {children}
      </g>
    </svg>
  );
}
