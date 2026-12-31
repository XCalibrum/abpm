// SPDX-License-Identifier: LicenseRef-ABPM
import type { CanvasStyle } from "@/shared/look";

/** Zachowanie stylu schematu, którego nie da się zapisać w `canvasStyles.css`. */
export interface CanvasTheme {
  /** stały motyw kanwy, niezależny od motywu aplikacji */
  scheme?: "light" | "dark";
  /** kolory gałęzi (bez wpisu: standardowe dla motywu) */
  branches?: readonly string[];
  /** pas pod przewodem: poświata, rzeka lawy, rura z wodą albo wydeptana ścieżka (bez koloru: kolor przewodu) */
  casing?: { color?: string; width: number; opacity: number };
  /** wzór na przewodzie: prąd, lawa, krople albo (nieruchome) kamyki */
  spark?: { color: string; halo: string; dash: string; width: number; still?: boolean };
}

export const CANVAS_THEMES: Record<CanvasStyle, CanvasTheme> = {
  standard: {},
  neutral: { branches: ["rgb(var(--muted))"] },
  neurolink: {
    scheme: "dark",
    branches: ["#22d3ee", "#c084fc", "#4ade80", "#f472b6", "#818cf8", "#facc15"],
    casing: { width: 8, opacity: 0.2 },
    spark: { color: "#e8fbff", halo: "#38d6ff", dash: "3 25", width: 2.5 },
  },
  volcano: {
    scheme: "dark",
    branches: ["#fb923c", "#facc15", "#f87171", "#f472b6", "#fdba74", "#e879f9"],
    casing: { color: "#ff4d00", width: 16, opacity: 0.6 },
    spark: { color: "#ffe08a", halo: "#ff5a1f", dash: "12 20", width: 6 },
  },
  water: {
    scheme: "light",
    branches: ["#0369a1", "#0f766e", "#4338ca", "#a21caf", "#b45309", "#be123c"],
    casing: { color: "#ffffff", width: 18, opacity: 0.7 },
    spark: { color: "#0ea5e9", halo: "#ffffff", dash: "0.1 17.9", width: 9 },
  },
  earth: {
    scheme: "light",
    branches: ["#7c2d12", "#365314", "#134e4a", "#831843", "#581c87", "#713f12"],
    casing: { color: "#6b4423", width: 18, opacity: 0.6 },
    spark: { color: "#f1e0bc", halo: "transparent", dash: "0.1 13.9", width: 5, still: true },
  },
};
