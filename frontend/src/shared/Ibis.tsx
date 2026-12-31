// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "./cn";
import type { PenguinProps } from "./Penguin";

/**
 * Ibis czczony, postać stylu `egypt`. Te same właściwości i współrzędne co pingwin (oczy w (67,56) i (93,56),
 * głowa w x 40..120), więc korona, okulary, czapki i dodatki sezonowe pasują bez przeliczania. Kolor agenta nosi
 * egipski kołnierz. Ruchy (`peng-*`) są wspólne z pingwinem. Tylko ozdoba (aria-hidden).
 */
const NECK = "M 60 66 C 66 84, 62 92, 52 104 L 108 104 C 98 92, 94 84, 100 66 Z";
const HEAD = "M 80 14 C 104 14, 116 34, 116 54 C 116 76, 100 88, 80 88 C 60 88, 44 76, 44 54 C 44 34, 56 14, 80 14 Z";
const BODY = "M 80 88 C 112 88, 132 108, 130 128 C 128 150, 106 160, 80 160 C 54 160, 32 150, 30 128 C 28 108, 48 88, 80 88 Z";
const PLUMES = "M 46 146 C 58 160, 102 160, 114 146 L 124 166 L 108 158 L 104 172 L 92 160 L 80 170 L 68 160 L 56 172 L 52 158 L 36 166 Z";
const WING_L = "M 40 100 C 22 108, 8 128, 8 144 C 10 152, 20 148, 28 140 C 38 130, 46 118, 48 106 Z";
const WING_R = "M 120 100 C 138 108, 152 128, 152 144 C 150 152, 140 148, 132 140 C 122 130, 114 118, 112 106 Z";
const TIP_L = "M 17 128 C 11 135, 8 140, 8 144 C 10 152, 20 148, 28 140 C 31 137, 33 134, 35 131 Z";
const TIP_R = "M 143 128 C 149 135, 152 140, 152 144 C 150 152, 140 148, 132 140 C 129 137, 127 134, 125 131 Z";
/** Długi dziób wygięty w dół i w bok. */
const BEAK = "M 70 65 C 72 59, 90 59, 92 66 C 94 96, 82 120, 52 134 C 70 114, 72 92, 70 65 Z";
const INK = "#1c1a22";
const GOLD = "#e0b04a";

export function Ibis({ color, mood = "idle", gaze, eyes, hidePupils = false, flapSec, still = false, viewBox = "0 -30 160 210", box, className, children, ...rest }: PenguinProps) {
  const eye = mood === "look-down" ? { x: 0, y: 3 } : mood === "happy" ? { x: 0, y: -1 } : (gaze ?? { x: 0, y: 0 });
  const flap = flapSec ?? (mood === "busy" ? 0.45 : mood === "happy" ? 0.7 : undefined);
  const move = still ? "" : "peng-";
  const wing = (d: string, tip: string, side: "l" | "r") => (
    <g style={flap ? { animationDuration: `${flap}s` } : undefined} className={move ? `${move}flap-${side}` : undefined}>
      {mood !== "shy" && (
        <>
          <path d={d} fill="#f7f1e3" stroke="#c9b791" strokeWidth={1.3} />
          <path d={tip} fill={INK} />
        </>
      )}
    </g>
  );
  return (
    <svg viewBox={viewBox} {...box} aria-hidden className={cn("peng select-none overflow-visible", className)} data-mood={mood} data-ibis="" {...rest}>
      <ellipse cx={80} cy={173} rx={46} ry={5} fill="#5a3d14" opacity={0.2} />
      <g className={move ? `${move}bounce` : undefined}>
        <g fill="none" stroke="#4a3b35" strokeWidth={4} strokeLinecap="round" strokeLinejoin="round">
          <path d="M 68 156 L 66 171 M 56 173 L 66 171 L 76 173" />
          <path d="M 92 156 L 94 171 M 84 173 L 94 171 L 104 173" />
        </g>
        <path d={PLUMES} fill={INK} />
        <path d={BODY} fill="#fffaf0" stroke="#c9b791" strokeWidth={1.4} />
        <path d={NECK} fill={INK} />
        {wing(WING_L, TIP_L, "l")}
        {wing(WING_R, TIP_R, "r")}
        <g className={mood === "oops" && !still ? "peng-no" : undefined}>
          <path d={HEAD} fill={INK} stroke="#8d7a5c" strokeOpacity={0.6} strokeWidth={1.4} />
          <g className={move ? `${move}blink` : undefined}>
            {/* kreska przy oku, jak na malowidłach */}
            <path d="M 59 57 L 49 62 M 101 57 L 111 62" stroke={GOLD} strokeWidth={2.4} strokeLinecap="round" />
            <circle cx={67} cy={56} r={7.5} fill="#fff" stroke={GOLD} strokeWidth={1.4} />
            <circle cx={93} cy={56} r={7.5} fill="#fff" stroke={GOLD} strokeWidth={1.4} />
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
        </g>
        {/* kołnierz w kolorze agenta */}
        <g data-testid="ibis-collar">
          <path d="M 57 84 Q 80 94, 103 84 L 116 101 Q 80 124, 44 101 Z" fill={color} stroke={GOLD} strokeWidth={2} strokeLinejoin="round" />
          <path d="M 52 93 Q 80 108, 108 93" fill="none" stroke={GOLD} strokeWidth={2} strokeDasharray="1.5 5" strokeLinecap="round" />
        </g>
        <g className={mood === "oops" && !still ? "peng-no" : undefined}>
          {mood === "happy" || mood === "oops" ? (
            <g fill="#4a4550" stroke="#8d8796" strokeWidth={1.2} strokeLinejoin="round">
              <path d={BEAK} transform="rotate(7 80 66)" />
              <path d="M 74 70 C 84 92, 90 110, 82 132 C 82 110, 74 92, 70 72 Z" />
            </g>
          ) : (
            <path d={BEAK} fill="#4a4550" stroke="#8d8796" strokeWidth={1.2} strokeLinejoin="round" />
          )}
        </g>
        {mood === "shy" && (
          <g fill="#f7f1e3" stroke="#c9b791" strokeWidth={1.4} data-testid="ibis-hands">
            <path d="M 40 104 C 32 76, 46 50, 66 46 C 80 46, 82 62, 70 66 C 58 70, 52 88, 52 106 Z" />
            <path d="M 120 104 C 128 76, 114 50, 94 46 C 80 46, 78 62, 90 66 C 102 70, 108 88, 108 106 Z" />
          </g>
        )}
        {children}
      </g>
    </svg>
  );
}
