// SPDX-License-Identifier: LicenseRef-ABPM
import { useId } from "react";
import { hueRgb, octopusPalette } from "@/modules/shell/LoginOctopus";
import { cn } from "@/shared/cn";
import { DroneIcon } from "@/shared/drones";
import { isCritterLook, useLook, usePhoto } from "@/shared/look";
import { PhotoFigure } from "@/shared/photo";
import { NeuralOctopus } from "@/shared/NeuralOctopus";
import { useTheme } from "@/shared/theme";
import { CRITTERS } from "@/shared/worlds";

/** Długa macka złożona w spinacz: od głowy trzema zawijasami do środka. */
const CLIP = "M 22 38 V 98 A 18 18 0 0 0 58 98 V 64 A 12 12 0 0 0 34 64 V 93 A 6 6 0 0 0 46 93 V 74";
/** Krótkie macki po lewej, prawe to ich lustrzane odbicie. */
const ARMS = ["M 21 30 C 10 28, 3 38, 5 45 C 7 51, 14 49, 12 44", "M 22 39 C 14 42, 9 52, 11 59 C 13 65, 19 63, 17 59"];
const HEAD = "M 40 3 C 59 3, 66 19, 63 32 C 61 42, 52 47, 40 47 C 28 47, 19 42, 17 32 C 14 19, 21 3, 40 3 Z";

/**
 * Ośmiornica ułożona w spinacz, przy zadaniu i w edytorze procesu. `busy`: kołysze się i wodzi oczami.
 * W stylu „neuro” ten sam kształt tworzy siatka neuronowa.
 */
export function ClipOctopus({ busy = false, className }: { busy?: boolean; className?: string }) {
  const id = useId().replace(/:/g, "");
  const look = useLook();
  const neuro = look === "neuro";
  const dark = useTheme().resolved === "dark";
  const photo = usePhoto();
  if (photo) {
    return (
      <span className={cn("clip flex items-end", busy && "clip-busy", className)}>
        <PhotoFigure color={`rgb(${hueRgb(200, dark)})`} mood={busy ? "busy" : "idle"} viewBox="0 0 160 178" className="clip-body h-full w-full" />
      </span>
    );
  }
  if (look === "drones") {
    return (
      <span className={cn("clip flex items-center", className)}>
        <DroneIcon color="#14b8a6" busy={busy} className="w-full" />
      </span>
    );
  }
  if (isCritterLook(look)) {
    const Critter = CRITTERS[look].Character;
    return (
      <span className={cn("clip flex items-end", busy && "clip-busy", className)}>
        <Critter color={`rgb(${hueRgb(200, dark)})`} mood={busy ? "busy" : "idle"} viewBox="0 0 160 178" className="clip-body h-full w-full" />
      </span>
    );
  }
  if (neuro) {
    return (
      <span className={cn("clip block", busy && "clip-busy", className)}>
        <NeuralOctopus shape="clip" fit={1.6} rgb={hueRgb(200, dark)} energy={busy ? 0.75 : 0.45} className="clip-body block h-full w-full" />
      </span>
    );
  }
  const c = octopusPalette(200);
  const limb = (d: string, width: number) => (
    <g fill="none" strokeLinecap="round">
      <path d={d} stroke={c.spot} strokeWidth={width + 1.4} />
      <path d={d} stroke={`url(#${id}-arm)`} strokeWidth={width} />
      <path className="octo-detail" d={d} stroke={c.sucker} strokeWidth={width / 3} strokeDasharray="0 6" />
    </g>
  );

  return (
    <svg viewBox="0 0 80 124" aria-hidden className={cn("clip overflow-visible", busy && "clip-busy", className)}>
      <defs>
        <linearGradient id={`${id}-arm`} gradientUnits="userSpaceOnUse" x1="0" y1="20" x2="0" y2="118">
          <stop offset="0" stopColor={c.armTop} />
          <stop offset="1" stopColor={c.armBottom} />
        </linearGradient>
        <linearGradient id={`${id}-body`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={c.bodyTop} />
          <stop offset="1" stopColor={c.bodyBottom} />
        </linearGradient>
      </defs>
      <ellipse className="octo-detail" cx="40" cy="121" rx="22" ry="3" fill="#000" opacity="0.16" />
      <g className="clip-body">
        {limb(CLIP, 9)}
        <g className="clip-arms">
          {ARMS.map((d) => (
            <g key={d}>
              {limb(d, 6)}
              <g transform="matrix(-1 0 0 1 80 0)">{limb(d, 6)}</g>
            </g>
          ))}
        </g>
        <path d={HEAD} fill={`url(#${id}-body)`} stroke={c.spot} strokeOpacity="0.5" />
        <g className="octo-detail" fill={c.spot} opacity="0.28">
          <circle cx="31" cy="11" r="2.8" />
          <circle cx="54" cy="14" r="2" />
          <circle cx="58" cy="24" r="1.4" />
        </g>
        <ellipse className="octo-detail" cx="24" cy="35" rx="4" ry="2.4" fill={c.cheek} opacity="0.5" />
        <ellipse className="octo-detail" cx="56" cy="35" rx="4" ry="2.4" fill={c.cheek} opacity="0.5" />
        <ellipse cx="31" cy="25" rx="7" ry="8" fill="#fff" />
        <ellipse cx="49" cy="25" rx="7" ry="8" fill="#fff" />
        <g className="clip-eyes">
          <circle cx="31" cy="26" r="3.8" fill="#1b1b2f" />
          <circle cx="49" cy="26" r="3.8" fill="#1b1b2f" />
          <circle cx="32.5" cy="24.4" r="1.3" fill="#fff" />
          <circle cx="50.5" cy="24.4" r="1.3" fill="#fff" />
        </g>
        <path d="M 35 37 Q 40 42, 45 37" fill="none" stroke="#1b1b2f" strokeWidth="1.8" strokeLinecap="round" />
      </g>
    </svg>
  );
}
