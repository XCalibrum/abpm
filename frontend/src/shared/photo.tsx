// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Tryb fotorealistyczny motywów: postać i tło jako zdjęcia (`public/photo/<styl>/`, wygenerowane Z-Image Turbo).
 * `PhotoFigure` ma te same właściwości i układ współrzędnych co rysunkowy pingwin, więc wchodzi wszędzie tam,
 * gdzie rysunek: stopy w y=172, czubek wysokiej postaci w y=8. Dodatki (korona, czapka) siadają na czubku zdjęcia.
 */
import { cn } from "./cn";
import { photoUrl, useLook, type Look } from "./look";
import type { PenguinProps } from "./Penguin";
import { PHOTO_TOPS, PHOTO_VARIANTS } from "./photoMeta";
import { useTheme } from "./theme";

const variantFor = (look: Look, color: string): number => [...color].reduce((sum, c) => sum + c.charCodeAt(0), 0) % (PHOTO_VARIANTS[look] ?? 1);

// rysunkowe właściwości (machanie, wzrok, oczy) są tu wyjęte, żeby nie trafiły na element svg
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function PhotoFigure({ look, color, mood = "idle", flapSec: _flap, still = false, viewBox = "0 -30 160 210", box, className, children, gaze: _gaze, eyes: _eyes, hidePupils: _hide, ...rest }: PenguinProps & { look?: Look }) {
  const active = useLook();
  const shown = look ?? active;
  const variant = variantFor(shown, color);
  // inne odmiany postaci mają tylko pozę spokojną, ruch robi CSS
  const pose = variant > 0 ? `idle${variant + 1}` : mood === "shy" ? "shy" : mood === "happy" ? "happy" : "idle";
  const top = PHOTO_TOPS[`${shown}/${pose}`] ?? 8;
  const move = still ? "" : "peng-";
  return (
    <svg viewBox={viewBox} {...box} aria-hidden className={cn("peng select-none overflow-visible", className)} data-mood={mood} data-penguin="photo" {...rest}>
      <ellipse cx={80} cy={170} rx={44} ry={5} fill={shown === "penguins" ? "#0b2a45" : color} opacity={shown === "penguins" ? 0.22 : 0.6} />
      <g className={move ? `${move}bounce` : undefined}>
        <g className={mood === "oops" && !still ? "peng-no" : undefined}>
          <image href={photoUrl(pose, shown)} x={-14.2} y={-7.6} width={188.4} height={188.4} />
          {shown === "penguins" && (
            <g data-testid="penguin-scarf" transform="translate(80 45) scale(0.6) translate(-80 -90)">
              <path d="M 49 84 Q 80 98, 111 84 L 114 93 Q 80 110, 46 93 Z" fill={color} />
              <path d="M 96 97 L 108 94 L 112 124 L 100 127 Z" fill={color} />
            </g>
          )}
          {children && <g transform={`translate(80 ${top}) scale(0.6) translate(-80 -8)`}>{children}</g>}
        </g>
      </g>
    </svg>
  );
}

/** Tło ekranów w trybie fotorealistycznym: dzień albo noc według motywu aplikacji. */
export function PhotoBackdrop({ className }: { className?: string }) {
  const look = useLook();
  const { resolved } = useTheme();
  return (
    <div aria-hidden data-testid="photo-backdrop" className={cn("pointer-events-none overflow-hidden", className)}>
      <img src={photoUrl(resolved === "dark" ? "night" : "day", look)} alt="" className="absolute inset-0 h-full w-full object-cover object-[75%_100%]" />
    </div>
  );
}
