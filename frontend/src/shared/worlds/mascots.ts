// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Rysunki stylów `volcano`, `space`, `dungeon` i `elves` jako same dane (ścieżki SVG), bez zależności. Ten sam plik
 * leży w XBPM Desktop (`src/renderer/src/mascots.ts`) i w aplikacji na telefon (`src/lib/mascots.ts`): po zmianie
 * skopiuj go tam. Postacie mają współrzędne pingwina (oczy w (67,56) i (93,56), głowa w x 40..120, grunt y≈173),
 * więc pasują do nich te same korony, okulary i czapki. `AGENT` w kolorze = kolor agenta.
 */

/** [ścieżka, wypełnienie (null = brak), obrys, grubość obrysu, krycie] */
export type Shape = readonly [d: string, fill: string | null, stroke?: string | null, width?: number, opacity?: number];

export type WorldId = "volcano" | "space" | "dungeon" | "elves";
export const WORLD_IDS: readonly WorldId[] = ["volcano", "space", "dungeon", "elves"];
export const isWorldId = (look: string | undefined): look is WorldId => WORLD_IDS.includes(look as WorldId);

export interface Mascot {
  /** za postacią (ogon, płomień, peleryna) */
  back: readonly Shape[];
  body: readonly Shape[];
  armL: readonly Shape[];
  armR: readonly Shape[];
  head: readonly Shape[];
  /** kontur białek oczu */
  eyeRim: string;
  /** na oczach (brwi, rzęsy) */
  brows: readonly Shape[];
  mouth: readonly Shape[];
  mouthOpen: readonly Shape[];
  /** przed głową (chusta, broda, kołnierz) */
  front: readonly Shape[];
  /** zasłonięte oczy przy wpisywaniu hasła */
  shy: readonly Shape[];
}

export function ellipse(cx: number, cy: number, rx: number, ry: number = rx): string {
  return `M ${cx - rx} ${cy} a ${rx} ${ry} 0 1 0 ${rx * 2} 0 a ${rx} ${ry} 0 1 0 ${-rx * 2} 0 Z`;
}

/* ---------- Wulkan: dinozaur ---------- */

const DINO = "#72b45c";
const DINO_EDGE = "#3d7433";
const DINO_LIGHT = "#dcebab";
const DINO_DARK = "#2a5424";
const PLATE = "#e8843c";

const dino: Mascot = {
  back: [
    ["M 108 140 C 138 150, 156 132, 154 110 C 146 128, 130 128, 116 118 Z", DINO, DINO_EDGE, 1.4],
    ["M 50 30 L 38 14 L 62 22 Z M 68 21 L 70 0 L 84 19 Z M 92 21 L 106 4 L 108 29 Z", PLATE, "#a9551c", 1.4],
    ["M 48 98 L 30 92 L 44 114 Z M 112 98 L 130 92 L 116 114 Z", PLATE, "#a9551c", 1.4],
  ],
  body: [
    ["M 80 90 C 110 90, 126 112, 124 136 C 122 158, 104 166, 80 166 C 56 166, 38 158, 36 136 C 34 112, 50 90, 80 90 Z", DINO, DINO_EDGE, 1.4],
    ["M 80 104 C 98 104, 106 122, 104 140 C 102 156, 92 160, 80 160 C 68 160, 58 156, 56 140 C 54 122, 62 104, 80 104 Z", DINO_LIGHT],
    ["M 62 128 h 36 M 61 140 h 38 M 64 151 h 32", null, "#b9cc7c", 2],
    ["M 46 158 h 26 q 6 14 -4 16 h -22 q -10 -2 0 -16 Z M 88 158 h 26 q 10 14 0 16 h -22 q -10 -2 -4 -16 Z", DINO, DINO_EDGE, 1.4],
    ["M 46 174 l 3 -6 l 4 6 M 56 174 l 3 -6 l 4 6 M 97 174 l 4 -6 l 3 6 M 107 174 l 4 -6 l 3 6", "#fff"],
  ],
  armL: [
    ["M 46 110 C 30 112, 24 126, 28 136 L 34 131 L 36 138 L 41 130 C 42 124, 46 122, 52 122 Z", DINO, DINO_EDGE, 1.4],
  ],
  armR: [
    ["M 114 110 C 130 112, 136 126, 132 136 L 126 131 L 124 138 L 119 130 C 118 124, 114 122, 108 122 Z", DINO, DINO_EDGE, 1.4],
  ],
  head: [
    ["M 80 18 C 106 18, 118 36, 116 56 C 115 66, 122 72, 120 84 C 116 100, 100 104, 80 104 C 60 104, 44 100, 40 84 C 38 72, 45 66, 44 56 C 42 36, 54 18, 80 18 Z", DINO, DINO_EDGE, 1.4],
    ["M 80 66 C 102 66, 116 72, 114 84 C 111 97, 97 100, 80 100 C 63 100, 49 97, 46 84 C 44 72, 58 66, 80 66 Z", "#8cc672"],
    [`${ellipse(70, 74, 2.4, 3)} ${ellipse(90, 74, 2.4, 3)}`, DINO_DARK],
    [`${ellipse(48, 70, 5, 3.5)} ${ellipse(112, 70, 5, 3.5)}`, "#f0a58c", null, 0, 0.6],
  ],
  eyeRim: DINO_EDGE,
  brows: [["M 58 45 q 9 -7 18 -1 M 102 45 q -9 -7 -18 -1", null, DINO_DARK, 2.6]],
  mouth: [
    ["M 58 84 Q 80 96, 102 84", null, DINO_DARK, 2.4],
    ["M 66 87 l 3 6 l 4 -4 Z M 87 89 l 4 4 l 3 -6 Z", "#fff"],
  ],
  mouthOpen: [
    ["M 58 82 Q 80 108, 102 82 Q 80 88, 58 82 Z", "#7a2e2a", DINO_DARK, 1.8],
    ["M 64 84 l 4 7 l 4 -5 Z M 76 86 l 4 7 l 4 -7 Z M 88 86 l 4 5 l 4 -7 Z", "#fff"],
  ],
  front: [
    ["M 54 100 Q 80 112, 106 100 L 102 109 L 80 130 L 58 109 Z", "AGENT", "#fff", 1.6],
  ],
  shy: [
    ["M 48 116 C 36 92, 42 56, 58 46 C 76 40, 84 58, 74 66 C 64 72, 56 92, 60 116 Z M 112 116 C 124 92, 118 56, 102 46 C 84 40, 76 58, 86 66 C 96 72, 104 92, 100 116 Z", DINO, DINO_EDGE, 1.4],
    ["M 66 50 l 8 3 M 67 59 l 8 0 M 94 50 l -8 3 M 93 59 l -8 0", null, DINO_DARK, 2.2],
  ],
};

/* ---------- Kosmos: rakieta ---------- */

const HULL = "#e8edf4";
const HULL_EDGE = "#8795ac";
const STEEL = "#566480";

const rocket: Mascot = {
  back: [
    ["M 62 156 C 62 176, 72 180, 80 196 C 88 180, 98 176, 98 156 Z", "#ffb13d"],
    ["M 70 156 C 70 168, 76 172, 80 182 C 84 172, 90 168, 90 156 Z", "#ffe27a"],
  ],
  body: [
    ["M 80 -18 C 110 6, 122 40, 122 80 C 122 110, 116 134, 108 150 L 52 150 C 44 134, 38 110, 38 80 C 38 40, 50 6, 80 -18 Z", HULL, HULL_EDGE, 1.6],
    ["M 80 -18 C 96 -5, 107 10, 113 28 Q 80 16, 47 28 C 53 10, 64 -5, 80 -18 Z", "AGENT", "#fff", 1.4],
    ["M 58 150 h 44 l -5 10 h -34 Z", STEEL, "#38435a", 1.4],
    ["M 41 108 Q 80 122, 119 108 L 117 119 Q 80 133, 43 119 Z", "AGENT"],
    [`${ellipse(52, 140, 2)} ${ellipse(66, 143, 2)} ${ellipse(94, 143, 2)} ${ellipse(108, 140, 2)}`, HULL_EDGE],
  ],
  armL: [["M 42 104 C 20 116, 14 140, 20 164 C 30 148, 40 142, 52 140 Z", "AGENT", "#fff", 1.6]],
  armR: [["M 118 104 C 140 116, 146 140, 140 164 C 130 148, 120 142, 108 140 Z", "AGENT", "#fff", 1.6]],
  head: [
    [ellipse(80, 66, 38), "#9fb0c9", STEEL, 1.6],
    [ellipse(80, 66, 33), "#d5ecff"],
    ["M 52 58 C 56 46, 66 37, 78 35", null, "#fff", 3],
    [`${ellipse(80, 30, 1.8)} ${ellipse(80, 102, 1.8)} ${ellipse(44, 66, 1.8)} ${ellipse(116, 66, 1.8)}`, "#eef3fb"],
  ],
  eyeRim: STEEL,
  brows: [],
  mouth: [["M 68 80 Q 80 90, 92 80", null, "#26324a", 2.4]],
  mouthOpen: [["M 68 78 Q 80 96, 92 78 Q 80 82, 68 78 Z", "#7a3b4e", "#26324a", 1.8]],
  front: [],
  shy: [
    ["M 48 44 h 64 a 34 34 0 0 1 2 26 h -68 a 34 34 0 0 1 2 -26 Z", "#8d9bb3", STEEL, 1.6],
    ["M 47 52 h 66 M 46 61 h 68", null, STEEL, 2],
  ],
};

/* ---------- Podziemia: krasnolud ---------- */

const SKIN = "#efbd94";
const SKIN_EDGE = "#b47c55";
const BEARD = "#c4602b";
const BEARD_EDGE = "#8a3d17";
const IRON = "#9aa5b3";
const IRON_EDGE = "#596373";
const LEATHER = "#6a4528";

const dwarf: Mascot = {
  back: [
    ["M 134 58 L 141 58 L 140 168 L 133 168 Z", "#8a5a30", "#57361a", 1.2],
    ["M 137 62 C 118 52, 116 34, 124 24 C 128 40, 134 44, 137 46 C 140 44, 146 40, 150 24 C 158 34, 156 52, 137 62 Z", IRON, IRON_EDGE, 1.4],
  ],
  body: [
    ["M 80 90 C 110 90, 124 108, 124 130 L 120 156 L 40 156 L 36 130 C 36 108, 50 90, 80 90 Z", "AGENT", "#00000055", 1.4],
    ["M 38 138 h 84 v 11 h -84 Z", LEATHER, "#402812", 1.2],
    ["M 71 135 h 18 v 17 h -18 Z", "#e0b04a", "#8d6a1f", 1.4],
    ["M 76 140 h 8 v 7 h -8 Z", LEATHER],
    ["M 48 156 h 24 v 10 q 0 9 -14 9 h -14 q -4 -10 4 -12 Z M 88 156 h 24 v 7 q 8 2 4 12 h -14 q -14 0 -14 -9 Z", "#4a3020", "#2b1a0e", 1.4],
  ],
  armL: [
    ["M 46 108 C 30 114, 22 130, 24 142 L 40 146 C 40 134, 46 126, 52 122 Z", "AGENT", "#00000055", 1.4],
    [ellipse(31, 147, 9), SKIN, SKIN_EDGE, 1.4],
  ],
  armR: [
    ["M 114 108 C 130 114, 138 124, 140 132 L 126 142 C 122 132, 114 126, 108 122 Z", "AGENT", "#00000055", 1.4],
    [ellipse(137, 135, 9), SKIN, SKIN_EDGE, 1.4],
  ],
  head: [
    [`${ellipse(45, 62, 7, 9)} ${ellipse(115, 62, 7, 9)}`, SKIN, SKIN_EDGE, 1.4],
    ["M 80 24 C 102 24, 114 40, 114 62 C 114 86, 100 98, 80 98 C 60 98, 46 86, 46 62 C 46 40, 58 24, 80 24 Z", SKIN, SKIN_EDGE, 1.4],
    ["M 44 42 C 44 14, 60 2, 80 2 C 100 2, 116 14, 116 42 Q 80 32, 44 42 Z", IRON, IRON_EDGE, 1.6],
    ["M 46 30 C 28 28, 24 12, 28 0 C 34 14, 42 16, 52 18 Z M 114 30 C 132 28, 136 12, 132 0 C 126 14, 118 16, 108 18 Z", "#f1e8d2", "#b3a482", 1.4],
    ["M 43 40 Q 80 28, 117 40 L 117 46 Q 80 35, 43 46 Z", "AGENT", IRON_EDGE, 1],
    ["M 76 2 h 8 v 30 h -8 Z", IRON_EDGE],
  ],
  eyeRim: SKIN_EDGE,
  brows: [["M 57 48 q 10 -8 20 -1 M 103 48 q -10 -8 -20 -1", null, BEARD_EDGE, 4]],
  mouth: [["M 72 85 Q 80 90, 88 85", null, "#5a1f10", 2.4]],
  mouthOpen: [["M 70 83 Q 80 99, 90 83 Q 80 87, 70 83 Z", "#5a1f10"]],
  front: [
    ["M 48 70 C 38 96, 48 120, 62 126 C 62 134, 72 142, 80 146 C 88 142, 98 134, 98 126 C 112 120, 122 96, 112 70 C 106 82, 98 80, 94 76 C 96 86, 90 98, 80 98 C 70 98, 64 86, 66 76 C 62 80, 54 82, 48 70 Z", BEARD, BEARD_EDGE, 1.6],
    ["M 62 108 q 4 12 12 18 M 98 108 q -4 12 -12 18 M 80 112 v 20", null, BEARD_EDGE, 1.8],
    ["M 80 76 C 72 84, 60 86, 52 80 C 60 78, 66 72, 80 72 C 94 72, 100 78, 108 80 C 100 86, 88 84, 80 76 Z", BEARD, BEARD_EDGE, 1.4],
    [ellipse(80, 68, 8.5, 7), "#e9a67e", SKIN_EDGE, 1.4],
  ],
  shy: [
    ["M 40 112 C 34 84, 46 58, 58 52 L 70 62 C 60 70, 56 92, 58 112 Z M 120 112 C 126 84, 114 58, 102 52 L 90 62 C 100 70, 104 92, 102 112 Z", "AGENT", "#00000055", 1.4],
    [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, SKIN, SKIN_EDGE, 1.4],
    ["M 60 50 v 11 M 66 48 v 13 M 100 50 v 11 M 94 48 v 13", null, SKIN_EDGE, 1.6],
  ],
};

/* ---------- Kraina elfów: elf z łukiem ---------- */

const ELF_SKIN = "#f6d5b3";
const ELF_EDGE = "#bd8c66";
const HAIR = "#e9c768";
const HAIR_EDGE = "#b08b30";
const TUNIC = "#4f8a54";
const TUNIC_EDGE = "#2f5c36";

const elf: Mascot = {
  back: [
    ["M 80 80 C 118 84, 134 130, 132 166 Q 80 150, 28 166 C 26 130, 42 84, 80 80 Z", "#35603f", "#22432b", 1.4],
    ["M 112 92 L 130 52 L 141 57 L 124 96 Z", "#8a5a30", "#57361a", 1.2],
    ["M 131 52 L 132 38 M 136 54 L 141 41 M 140 57 L 149 47", null, "#e8dcc0", 2],
    ["M 132 38 l -5 6 l 9 2 Z M 141 41 l -6 4 l 7 5 Z M 149 47 l -8 2 l 4 8 Z", "AGENT"],
  ],
  body: [
    ["M 80 92 C 102 92, 114 108, 114 128 L 118 156 Q 80 166, 42 156 L 46 128 C 46 108, 58 92, 80 92 Z", TUNIC, TUNIC_EDGE, 1.4],
    ["M 46 133 h 68 v 9 h -68 Z", "#7a5230", "#4c3016", 1.2],
    [ellipse(80, 137.5, 6), "#e0b04a", "#8d6a1f", 1.2],
    ["M 62 156 h 14 v 18 h -20 q -4 -8 6 -10 Z M 84 156 h 14 v 8 q 10 2 6 10 h -20 Z", "#6b4a2a", "#3f2a15", 1.4],
  ],
  armL: [
    ["M 52 108 C 38 112, 30 122, 26 132 L 36 140 C 42 130, 48 124, 58 122 Z", TUNIC, TUNIC_EDGE, 1.4],
    ["M 22 84 C -2 108, -2 150, 22 174", null, "#8a5a30", 5],
    ["M 22 84 L 22 174", null, "#e8dcc0", 1.4],
    [ellipse(29, 137, 7.5), ELF_SKIN, ELF_EDGE, 1.4],
  ],
  armR: [
    ["M 108 108 C 122 112, 130 124, 134 136 L 122 144 C 118 134, 112 126, 102 122 Z", TUNIC, TUNIC_EDGE, 1.4],
    [ellipse(130, 142, 7.5), ELF_SKIN, ELF_EDGE, 1.4],
  ],
  head: [
    ["M 80 14 C 112 14, 122 44, 118 76 C 117 92, 124 102, 126 112 C 110 112, 102 104, 100 96 L 60 96 C 58 104, 50 112, 34 112 C 36 102, 43 92, 42 76 C 38 44, 48 14, 80 14 Z", HAIR, HAIR_EDGE, 1.4],
    ["M 50 58 C 36 56, 22 44, 18 34 C 32 36, 46 42, 54 50 Z M 110 58 C 124 56, 138 44, 142 34 C 128 36, 114 42, 106 50 Z", ELF_SKIN, ELF_EDGE, 1.4],
    ["M 80 24 C 100 24, 111 40, 111 60 C 111 84, 94 100, 80 102 C 66 100, 49 84, 49 60 C 49 40, 60 24, 80 24 Z", ELF_SKIN, ELF_EDGE, 1.4],
    ["M 49 54 C 48 28, 62 18, 80 18 C 98 18, 112 28, 111 54 C 100 48, 92 40, 88 30 C 80 44, 64 50, 49 54 Z", HAIR, HAIR_EDGE, 1.4],
    [`${ellipse(58, 72, 5.5, 3.5)} ${ellipse(102, 72, 5.5, 3.5)}`, "#f0a58c", null, 0, 0.55],
    ["M 80 66 q 3 6 -2 8", null, ELF_EDGE, 1.6],
    ["M 52 36 Q 80 22, 108 36", null, "AGENT", 5],
    ["M 80 22 l 6 7 l -6 8 l -6 -8 Z", "AGENT", "#fff", 1.4],
  ],
  eyeRim: ELF_EDGE,
  brows: [["M 59 46 q 8 -5 16 -1 M 101 46 q -8 -5 -16 -1", null, HAIR_EDGE, 2.2]],
  mouth: [["M 70 82 Q 80 90, 90 82", null, "#7a3b2e", 2.2]],
  mouthOpen: [["M 70 80 Q 80 96, 90 80 Q 80 84, 70 80 Z", "#7a3b2e"]],
  front: [["M 58 96 Q 80 112, 102 96 L 106 108 Q 80 124, 54 108 Z", "AGENT", "#fff", 1.6]],
  shy: [
    ["M 44 114 C 38 88, 48 62, 60 54 L 72 64 C 62 72, 58 94, 60 114 Z M 116 114 C 122 88, 112 62, 100 54 L 88 64 C 98 72, 102 94, 100 114 Z", TUNIC, TUNIC_EDGE, 1.4],
    [`${ellipse(67, 56, 11.5, 10)} ${ellipse(93, 56, 11.5, 10)}`, ELF_SKIN, ELF_EDGE, 1.4],
    ["M 62 50 v 10 M 68 48 v 12 M 98 50 v 10 M 92 48 v 12", null, ELF_EDGE, 1.4],
  ],
};

export const MASCOTS: Record<WorldId, Mascot> = { volcano: dino, space: rocket, dungeon: dwarf, elves: elf };

/* ---------- Zadania i pociski: środek w (0,0), około 40 jednostek, przód w prawo ---------- */

export const METEOR: readonly Shape[] = [
  ["M 2 -13 C -14 -14, -26 -8, -40 -11 C -30 -4, -34 0, -44 1 C -32 4, -30 8, -38 13 C -22 11, -12 15, 4 13 Z", "#ff8a2a", null, 0, 0.85],
  ["M 2 -9 C -10 -8, -18 -3, -26 -3 C -20 1, -22 4, -28 7 C -14 7, -8 10, 4 9 Z", "#ffd34d"],
  ["M 4 -13 L 14 -10 L 19 -1 L 15 10 L 4 14 L -7 9 L -10 -2 L -5 -11 Z", "#6b4a3c", "AGENT", 2.4],
  [`${ellipse(1, -4, 3.5)} ${ellipse(10, 4, 2.6)} ${ellipse(-1, 7, 1.8)}`, "#3f2a22"],
  [ellipse(12, -5, 2), "#ffb13d"],
];

const ASTEROID: readonly Shape[] = [
  ["M -3 -17 L 11 -13 L 18 -3 L 14 11 L 2 17 L -12 13 L -18 1 L -14 -11 Z", "#8b8478", "AGENT", 2.4],
  [`${ellipse(-6, -5, 4)} ${ellipse(7, 3, 3)} ${ellipse(-3, 9, 2.2)}`, "#635d52"],
  [ellipse(6, -8, 1.8), "#b9b2a4"],
];

const UFO: readonly Shape[] = [
  ["M -9 -3 C -9 -17, 9 -17, 9 -3 Z", "#a8e8ff", "#4f93b8", 1.2],
  [ellipse(0, -6, 3.4, 4), "#7ad06a"],
  [`${ellipse(-1.4, -7, 0.9, 1.3)} ${ellipse(1.4, -7, 0.9, 1.3)}`, "#17301a"],
  ["M -20 2 C -16 -6, 16 -6, 20 2 C 14 9, -14 9, -20 2 Z", "#b7c2d4", "#5c6884", 1.4],
  ["M -20 2 C -10 5, 10 5, 20 2", null, "AGENT", 3],
  [`${ellipse(-11, 3, 1.8)} ${ellipse(0, 4.4, 1.8)} ${ellipse(11, 3, 1.8)}`, "#ffe45e"],
  ["M -6 8 L -12 18 L 12 18 L 6 8 Z", "#9ff5d0", null, 0, 0.35],
];

const FIEND: readonly Shape[] = [
  ["M -2 -20 C 2 -10, 8 -14, 9 -18 C 14 -10, 18 -4, 16 6 C 14 14, 6 18, -1 18 C -10 18, -17 12, -16 3 C -16 -3, -12 -6, -12 -12 C -8 -6, -6 -6, -5 -8 C -6 -13, -4 -17, -2 -20 Z", "#ff6a1f", "AGENT", 2.2],
  ["M 0 -8 C 4 -2, 8 -3, 10 2 C 12 10, 6 15, -1 15 C -8 15, -11 10, -10 5 C -8 0, -2 0, 0 -8 Z", "#ffc53d"],
  ["M -5 0 l 7 3 l -6 3 Z M 11 0 l -7 3 l 6 3 Z", "#3a0d05"],
  ["M -4 10 L -1 13 L 2 10 L 5 13 L 8 10", null, "#3a0d05", 1.8],
  ["M -15 6 l -6 -2 m 37 2 l 6 -3 M -6 18 l -2 4 M 6 18 l 3 4", null, "#ff8a2a", 3],
];

const MUSHROOM: readonly Shape[] = [
  ["M -6 0 h 12 l 2 14 q -8 4 -16 0 Z", "#f3e6cc", "#b59e75", 1.2],
  ["M -18 1 C -18 -22, 18 -22, 18 1 Q 0 7, -18 1 Z", "#d94f3d", "AGENT", 2.2],
  [`${ellipse(-8, -7, 3)} ${ellipse(4, -12, 3.4)} ${ellipse(10, -3, 2.4)}`, "#fff5e0"],
];

const BERRIES: readonly Shape[] = [
  ["M 0 -8 C 2 -14, 6 -17, 12 -17", null, "#4c7a35", 2],
  ["M 2 -12 C 8 -16, 16 -14, 19 -8 C 12 -6, 5 -7, 2 -12 Z", "#6fae4a", "#44702c", 1],
  [`${ellipse(-8, 0, 8)} ${ellipse(7, 1, 8)} ${ellipse(-1, 11, 8)}`, "#8e3fa8", "AGENT", 2],
  [`${ellipse(-10.5, -2.5, 2)} ${ellipse(4.5, -1.5, 2)} ${ellipse(-3.5, 8.5, 2)}`, "#e6c6f2"],
];

const APPLE: readonly Shape[] = [
  ["M 0 -9 C 14 -16, 20 0, 14 10 C 9 18, 4 14, 0 14 C -4 14, -9 18, -14 10 C -20 0, -14 -16, 0 -9 Z", "#d9433a", "AGENT", 2.2],
  ["M 0 -9 q 0 -7 4 -10", null, "#6a4528", 2.4],
  ["M 3 -15 C 8 -20, 15 -18, 16 -13 C 11 -11, 5 -11, 3 -15 Z", "#6fae4a"],
  [ellipse(-7, -1, 2.6, 4), "#ffb3a8"],
];

export const TASKS: Record<WorldId, readonly (readonly Shape[])[]> = {
  volcano: [METEOR],
  space: [ASTEROID, UFO],
  dungeon: [FIEND],
  elves: [MUSHROOM, BERRIES, APPLE],
};

export const SHOTS: Record<WorldId, readonly Shape[]> = {
  volcano: [
    [ellipse(0, 0, 11), "#ff7a1f", null, 0, 0.45],
    ["M -2 -8 L 6 -5 L 8 3 L 2 8 L -6 6 L -8 -2 Z", "#4a2a20", "#ffb13d", 2],
    [`${ellipse(1, -1, 2.4)} ${ellipse(-3, 3, 1.6)}`, "#ffd34d"],
  ],
  space: [
    [ellipse(0, 0, 10), "#4ff0ff", null, 0, 0.35],
    ["M -16 -3 L 6 -4 C 11 -4, 11 4, 6 4 L -16 3 Z", "#4ff0ff"],
    [ellipse(4, 0, 4, 2.6), "#fff"],
  ],
  dungeon: [
    ["M -11 -2 h 16 v 4 h -16 Z", "#8a5a30", "#4c3016", 1],
    ["M 3 -9 h 9 v 18 h -9 Z", "#aab4c2", "#4a5464", 1.4],
  ],
  elves: [
    ["M -15 0 H 8", null, "#e8d9b4", 2.4],
    ["M 6 -5 L 16 0 L 6 5 Z", "#cfd8e3", "#5c6884", 1],
    ["M -15 0 l -5 -5 h 6 l 5 5 l -5 5 h -6 Z", "#d94f3d"],
  ],
};
