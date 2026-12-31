// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "../cn";
import type { PenguinProps } from "../Penguin";
import { mascotFor, variantOf, type Shape, type WorldId } from "./mascots";

/** Kształty z danych jako ścieżki SVG; `color` wstawia się w miejsce `AGENT`. */
export function Shapes({ shapes, color }: { shapes: readonly Shape[]; color: string }) {
  const paint = (value: string | null | undefined) => (value === "AGENT" ? color : (value ?? "none"));
  return (
    <>
      {shapes.map(([d, fill, stroke, width, opacity], i) => (
        <path key={i} d={d} fill={paint(fill)} stroke={stroke ? paint(stroke) : undefined} strokeWidth={width || undefined} opacity={opacity} strokeLinecap="round" strokeLinejoin="round" />
      ))}
    </>
  );
}

/** Dinozaur, rakieta, krasnolud albo elf (odmiana z `variant`, domyślnie z koloru): te same właściwości i ruchy (`peng-*`) co pingwin. Tylko ozdoba. */
export function Mascot({ world, variant, color, mood = "idle", gaze, eyes, hidePupils = false, flapSec, still = false, viewBox = "0 -30 160 210", box, className, children, ...rest }: PenguinProps & { world: WorldId; variant?: number }) {
  const kind = variant ?? variantOf(world, color);
  const m = mascotFor(world, color, kind);
  const eye = mood === "look-down" ? { x: 0, y: 3 } : mood === "happy" ? { x: 0, y: -1 } : (gaze ?? { x: 0, y: 0 });
  const flap = flapSec ?? (mood === "busy" ? 0.45 : mood === "happy" ? 0.7 : undefined);
  const move = still ? "" : "peng-";
  const arm = (shapes: readonly Shape[], side: "l" | "r") => (
    <g style={flap ? { animationDuration: `${flap}s` } : undefined} className={move ? `${move}flap-${side}` : undefined}>
      {mood !== "shy" && <Shapes shapes={shapes} color={color} />}
    </g>
  );
  return (
    <svg viewBox={viewBox} {...box} aria-hidden className={cn("peng select-none overflow-visible", className)} data-mood={mood} data-mascot={world} data-variant={kind} {...rest}>
      <ellipse cx={80} cy={176} rx={48} ry={5} fill="#000" opacity={0.2} />
      <g className={move ? `${move}bounce` : undefined}>
        <Shapes shapes={m.back} color={color} />
        <Shapes shapes={m.body} color={color} />
        {arm(m.armL, "l")}
        {arm(m.armR, "r")}
        <g className={mood === "oops" && !still ? "peng-no" : undefined}>
          <Shapes shapes={m.head} color={color} />
          <g className={move ? `${move}blink` : undefined}>
            <circle cx={67} cy={56} r={7.5} fill="#fff" stroke={m.eyeRim} strokeWidth={1.2} />
            <circle cx={93} cy={56} r={7.5} fill="#fff" stroke={m.eyeRim} strokeWidth={1.2} />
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
          <Shapes shapes={m.brows} color={color} />
          {/* broda krasnoluda leży na twarzy, więc usta są nad nią */}
          {world === "dungeon" && <Shapes shapes={m.front} color={color} />}
          <Shapes shapes={mood === "happy" || mood === "oops" ? m.mouthOpen : m.mouth} color={color} />
        </g>
        {world !== "dungeon" && (
          <g data-testid="mascot-front">
            <Shapes shapes={m.front} color={color} />
          </g>
        )}
        {mood === "shy" && (
          <g data-testid="mascot-hands">
            <Shapes shapes={m.shy} color={color} />
          </g>
        )}
        {children}
      </g>
    </svg>
  );
}
