// SPDX-License-Identifier: LicenseRef-ABPM
import { EyeStyle, WornAccessory } from "@/modules/agents/Octopus";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import type { OctopusAccessory, OctopusEyes } from "@/modules/agents/octopusLook";
import { LoginOctopus, realisticPalette } from "@/modules/shell/LoginOctopus";
import { SEA_HUE } from "./scene/draw";
import type { OctoState } from "./scene/model";

/** Układ rysunku `Octopus` (dodatki i oczy wykonawcy) przeniesiony na oczy ośmiornicy z ekranu logowania. */
const FIT = "translate(120 64) scale(1.23) translate(-80 -56)";

/** Obrażenia przegranej: skreślone oczy i rany na głowie. */
function Damage() {
  return (
    <g fill="none" strokeLinecap="round" data-testid="sea-octo-damage">
      {[104, 136].map((cx) => (
        <g key={cx}>
          <ellipse cx={cx} cy={64} rx={11.5} ry={10.5} fill="#f4ead0" />
          <path d={`M ${cx - 6} 58 L ${cx + 6} 70 M ${cx + 6} 58 L ${cx - 6} 70`} stroke="#1b1b1b" strokeWidth={3.2} />
        </g>
      ))}
      <path d="M 92 24 L 108 40 M 100 24 L 96 36 M 144 34 L 156 50 M 158 36 L 142 48 M 112 84 L 128 90" stroke="#ff3b30" strokeWidth={3} />
    </g>
  );
}

/**
 * Ośmiornica Zatoki: ta sama realistyczna, co na ekranie logowania, w odcieniu koloru agenta. Dodatek i oczy
 * wykonawcy, uderzenie macką w statek i obrażenia, gdy agent kończy ostatnie zadanie.
 */
export function SeaOctopus({ color, accessory = "none", eyes = "normal", strike, state, dying, slap = false }: { color: AvatarColor; accessory?: OctopusAccessory; eyes?: OctopusEyes; strike?: { x: number; y: number; key: number }; state: OctoState; dying: boolean; slap?: boolean }) {
  const hue = SEA_HUE[color];
  const c = realisticPalette(hue);
  const right = (strike?.x ?? 0) >= 0;
  const from = { x: right ? 162 : 78, y: 80 };
  const to = strike ? { x: 120 + strike.x, y: 66 + strike.y } : from;
  const motion = dying ? "sea-octo-sink" : [state === "hit" && "octo-shake", slap && "sea-octo-slap"].filter(Boolean).join(" ");
  return (
    <div className={`sea-octo ${motion}`}>
      <LoginOctopus
        realistic
        still
        hue={hue}
        mood={dying ? "oops" : state === "aiming" ? "look-down" : "idle"}
        className="w-full"
        overlay={
          <>
            {!dying && <EyeStyle eyes={eyes} fill={c.bodyTop} transform={FIT} />}
            {!dying && (
              <g transform={FIT}>
                <WornAccessory kind={accessory} />
              </g>
            )}
            {strike && !dying && <path key={strike.key} className="octo-strike" pathLength={1} d={`M ${from.x} ${from.y} Q ${(from.x + to.x) / 2 + (right ? 20 : -20)} ${Math.min(from.y, to.y) - 26}, ${to.x} ${to.y}`} fill="none" stroke={c.armTop} strokeWidth={11} strokeLinecap="round" />}
            {dying && <Damage />}
          </>
        }
      />
    </div>
  );
}
