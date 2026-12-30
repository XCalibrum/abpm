// SPDX-License-Identifier: LicenseRef-ABPM
/** Przygaszone kolory stylu `sea`: ten sam odcień co kolor agenta, ale bez jaskrawości. */

import type { AvatarColor } from "@/modules/agents/agentsApi";

/** Odcień skóry ośmiornicy dla koloru agenta. */
export const SEA_HUE: Record<AvatarColor, number> = { blue: 215, teal: 175, green: 125, amber: 40, orange: 20, red: 2, pink: 330, violet: 270 };

export function calmColor(color: AvatarColor | undefined, lightness = 52): string {
  return `hsl(${SEA_HUE[color ?? "blue"] ?? SEA_HUE.blue}, 30%, ${lightness}%)`;
}
