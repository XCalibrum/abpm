// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Rysunki stylów `volcano`, `space`, `dungeon`, `elves`, `cats`, `dogs` i `christmas` jako same dane (ścieżki SVG), bez zależności. Ten sam plik
 * leży w XBPM Desktop (`src/renderer/src/mascots.ts`) i w aplikacji na telefon (`src/lib/mascots.ts`): po zmianie
 * skopiuj go tam. Postacie mają współrzędne pingwina (oczy w (67,56) i (93,56), głowa w x 40..120, grunt y≈173),
 * więc pasują do nich te same korony, okulary i czapki. `AGENT` w kolorze = kolor agenta.
 */

/** [ścieżka, wypełnienie (null = brak), obrys, grubość obrysu, krycie] */
export type Shape = readonly [d: string, fill: string | null, stroke?: string | null, width?: number, opacity?: number];

export type WorldId = "volcano" | "space" | "dungeon" | "elves" | "cats" | "dogs" | "christmas";
export const WORLD_IDS: readonly WorldId[] = ["volcano", "space", "dungeon", "elves", "cats", "dogs", "christmas"];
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

/* Pozostałe gatunki: triceratops, stegozaur i pterodaktyl (kolor agenta nadal na chuście). */

/** Tułów, brzuch i stopy dinozaura w barwach gatunku. */
const dinoBody = (skin: string, edge: string, belly: string, stripe: string): readonly Shape[] => [
  ["M 80 90 C 110 90, 126 112, 124 136 C 122 158, 104 166, 80 166 C 56 166, 38 158, 36 136 C 34 112, 50 90, 80 90 Z", skin, edge, 1.4],
  ["M 80 104 C 98 104, 106 122, 104 140 C 102 156, 92 160, 80 160 C 68 160, 58 156, 56 140 C 54 122, 62 104, 80 104 Z", belly],
  ["M 62 128 h 36 M 61 140 h 38 M 64 151 h 32", null, stripe, 2],
  ["M 46 158 h 26 q 6 14 -4 16 h -22 q -10 -2 0 -16 Z M 88 158 h 26 q 10 14 0 16 h -22 q -10 -2 -4 -16 Z", skin, edge, 1.4],
  ["M 46 174 l 3 -6 l 4 6 M 56 174 l 3 -6 l 4 6 M 97 174 l 4 -6 l 3 6 M 107 174 l 4 -6 l 3 6", "#fff"],
];

/** Dłonie na oczach; `paws` to para łap. */
const dinoShy = (skin: string, edge: string, dark: string): readonly Shape[] => [
  ["M 48 116 C 36 92, 42 56, 58 46 C 76 40, 84 58, 74 66 C 64 72, 56 92, 60 116 Z M 112 116 C 124 92, 118 56, 102 46 C 84 40, 76 58, 86 66 C 96 72, 104 92, 100 116 Z", skin, edge, 1.4],
  ["M 66 50 l 8 3 M 67 59 l 8 0 M 94 50 l -8 3 M 93 59 l -8 0", null, dark, 2.2],
];

const TRIKE = "#d99a4e";
const TRIKE_EDGE = "#8f5a22";

const triceratops: Mascot = {
  back: [
    ["M 108 142 C 136 152, 152 142, 154 126 C 142 134, 128 130, 116 118 Z", TRIKE, TRIKE_EDGE, 1.4],
    ["M 24 62 C 16 40, 26 34, 34 36 C 30 18, 44 14, 52 18 C 54 0, 70 0, 80 6 C 90 0, 106 0, 108 18 C 116 14, 130 18, 126 36 C 134 34, 144 40, 136 62 C 144 72, 132 92, 112 92 L 48 92 C 28 92, 16 72, 24 62 Z", "#b5673a", "#7a3e1e", 1.6],
    [`${ellipse(36, 52, 5)} ${ellipse(52, 28, 5.5)} ${ellipse(80, 18, 6)} ${ellipse(108, 28, 5.5)} ${ellipse(124, 52, 5)}`, "#f0c875"],
  ],
  body: dinoBody(TRIKE, TRIKE_EDGE, "#f6e2b4", "#d8bd80"),
  armL: [["M 46 110 C 32 114, 26 132, 26 148 C 28 156, 42 156, 44 148 C 44 136, 48 128, 54 122 Z", TRIKE, TRIKE_EDGE, 1.4]],
  armR: [["M 114 110 C 128 114, 134 132, 134 148 C 132 156, 118 156, 116 148 C 116 136, 112 128, 106 122 Z", TRIKE, TRIKE_EDGE, 1.4]],
  head: [
    ["M 80 28 C 104 28, 116 44, 116 62 C 116 80, 104 90, 98 98 C 92 106, 68 106, 62 98 C 56 90, 44 80, 44 62 C 44 44, 56 28, 80 28 Z", TRIKE, TRIKE_EDGE, 1.4],
    ["M 52 42 C 42 30, 40 16, 42 2 C 54 12, 62 24, 66 34 Z M 108 42 C 118 30, 120 16, 118 2 C 106 12, 98 24, 94 34 Z", "#fbf3da", "#b3a482", 1.4],
    ["M 66 88 Q 80 80, 94 88 C 92 100, 86 108, 80 110 C 74 108, 68 100, 66 88 Z", "#e8c27a", TRIKE_EDGE, 1.4],
    ["M 73 74 L 80 60 L 87 74 Q 80 78, 73 74 Z", "#fbf3da", "#b3a482", 1.4],
    [`${ellipse(71, 84, 2)} ${ellipse(89, 84, 2)}`, "#6e421a"],
    [`${ellipse(53, 74, 5, 3.5)} ${ellipse(107, 74, 5, 3.5)}`, "#f08a70", null, 0, 0.55],
  ],
  eyeRim: TRIKE_EDGE,
  brows: [["M 59 46 q 8 -5 16 -1 M 101 46 q -8 -5 -16 -1", null, "#6e421a", 2.6]],
  mouth: [["M 69 94 Q 80 100, 91 94", null, "#6e421a", 2.4]],
  mouthOpen: [["M 68 92 Q 80 110, 92 92 Q 80 98, 68 92 Z", "#7a2e2a", "#6e421a", 1.6]],
  front: [["M 54 100 Q 64 106, 68 108 L 80 130 L 92 108 Q 96 106, 106 100 L 102 110 L 80 134 L 58 110 Z", "AGENT", "#fff", 1.6]],
  shy: dinoShy(TRIKE, TRIKE_EDGE, "#6e421a"),
};

const STEGO = "#4aa9b4";
const STEGO_EDGE = "#23707c";

const stegosaurus: Mascot = {
  back: [
    ["M 108 140 C 134 150, 150 140, 152 122 C 138 130, 126 126, 116 116 Z", STEGO, STEGO_EDGE, 1.4],
    ["M 140 130 L 150 104 L 153 128 Z M 150 126 L 168 112 L 156 134 Z", "#f4efe0", "#9a947f", 1.2],
    ["M 66 30 L 68 -6 L 80 -16 L 92 -6 L 94 30 Z M 46 40 L 34 10 L 44 -2 L 60 6 L 66 30 Z M 114 40 L 126 10 L 116 -2 L 100 6 L 94 30 Z M 46 66 L 22 48 L 24 34 L 40 30 L 54 44 Z M 114 66 L 138 48 L 136 34 L 120 30 L 106 44 Z", "#f0b53c", "#a86f14", 1.6],
  ],
  body: dinoBody(STEGO, STEGO_EDGE, "#d3eee2", "#a5d2c2"),
  armL: [["M 46 112 C 32 116, 26 132, 26 146 C 30 154, 42 154, 44 146 C 44 136, 48 128, 54 122 Z", STEGO, STEGO_EDGE, 1.4]],
  armR: [["M 114 112 C 128 116, 134 132, 134 146 C 130 154, 118 154, 116 146 C 116 136, 112 128, 106 122 Z", STEGO, STEGO_EDGE, 1.4]],
  head: [
    ["M 80 26 C 100 26, 108 40, 108 56 C 108 70, 112 78, 110 88 C 108 102, 94 108, 80 108 C 66 108, 52 102, 50 88 C 48 78, 52 70, 52 56 C 52 40, 60 26, 80 26 Z", STEGO, STEGO_EDGE, 1.4],
    [ellipse(80, 88, 25, 16), "#7cc8c9"],
    [`${ellipse(72, 80, 2, 2.6)} ${ellipse(88, 80, 2, 2.6)}`, "#134a53"],
    [`${ellipse(62, 44, 2.6)} ${ellipse(97, 40, 2)} ${ellipse(80, 36, 3)}`, "#2f8a95"],
    [`${ellipse(56, 72, 4.5, 3)} ${ellipse(104, 72, 4.5, 3)}`, "#f0a58c", null, 0, 0.6],
  ],
  eyeRim: STEGO_EDGE,
  brows: [],
  mouth: [["M 66 93 Q 80 101, 94 93", null, "#134a53", 2.4]],
  mouthOpen: [["M 66 91 Q 80 110, 94 91 Q 80 97, 66 91 Z", "#7a2e2a", "#134a53", 1.6]],
  front: [["M 56 104 Q 80 118, 104 104 L 100 113 L 80 134 L 60 113 Z", "AGENT", "#fff", 1.6]],
  shy: dinoShy(STEGO, STEGO_EDGE, "#134a53"),
};

const PTERA = "#c9605a";
const PTERA_EDGE = "#84302d";

const pterodactyl: Mascot = {
  back: [["M 92 36 C 108 10, 128 0, 150 -8 C 140 14, 128 30, 108 48 Z", "#f0a13c", "#a8641a", 1.6]],
  body: [
    ["M 80 92 C 100 92, 112 112, 110 134 C 108 154, 96 162, 80 162 C 64 162, 52 154, 50 134 C 48 112, 60 92, 80 92 Z", PTERA, PTERA_EDGE, 1.4],
    [ellipse(80, 134, 19, 24), "#f4cfa8"],
    ["M 62 158 h 14 v 10 l 6 8 h -10 l -3 -5 l -3 5 h -10 l 6 -8 Z M 84 158 h 14 v 10 l 6 8 h -10 l -3 -5 l -3 5 h -10 l 6 -8 Z", "#f0a13c", "#a8641a", 1.2],
  ],
  armL: [
    ["M 58 108 C 36 96, 14 92, -6 100 C 4 108, 4 116, 2 126 C 14 120, 22 124, 24 136 C 34 128, 44 132, 46 144 C 50 132, 52 128, 58 128 Z", "#de7f6c", PTERA_EDGE, 1.6],
    ["M 58 110 C 36 98, 14 94, -6 100", null, PTERA_EDGE, 4],
  ],
  armR: [
    ["M 102 108 C 124 96, 146 92, 166 100 C 156 108, 156 116, 158 126 C 146 120, 138 124, 136 136 C 126 128, 116 132, 114 144 C 110 132, 108 128, 102 128 Z", "#de7f6c", PTERA_EDGE, 1.6],
    ["M 102 110 C 124 98, 146 94, 166 100", null, PTERA_EDGE, 4],
  ],
  head: [
    ["M 80 26 C 100 26, 112 40, 112 58 C 112 78, 98 92, 80 92 C 62 92, 48 78, 48 58 C 48 40, 60 26, 80 26 Z", PTERA, PTERA_EDGE, 1.4],
    ["M 60 68 Q 80 60, 100 68 C 94 88, 86 106, 80 116 C 74 106, 66 88, 60 68 Z", "#f4b740", "#a8641a", 1.6],
    [`${ellipse(74, 73, 1.6, 2.4)} ${ellipse(86, 73, 1.6, 2.4)}`, "#7a4a0f"],
    [`${ellipse(55, 68, 4.5, 3)} ${ellipse(105, 68, 4.5, 3)}`, "#f7b7a0", null, 0, 0.7],
  ],
  eyeRim: PTERA_EDGE,
  brows: [["M 58 45 q 9 -6 18 0 M 102 45 q -9 -6 -18 0", null, "#5a1c1a", 2.6]],
  mouth: [["M 66 82 Q 80 90, 94 82", null, "#7a4a0f", 2]],
  mouthOpen: [["M 65 80 Q 80 102, 95 80 Q 80 88, 65 80 Z", "#7a2e2a", "#7a4a0f", 1.6]],
  front: [["M 60 92 Q 70 98, 74 100 L 80 118 L 86 100 Q 90 98, 100 92 L 98 102 L 80 124 L 62 102 Z", "AGENT", "#fff", 1.4]],
  shy: [
    ["M 52 122 C 22 100, 22 56, 56 44 C 78 40, 88 58, 80 68 C 66 66, 60 80, 70 120 Z M 108 122 C 138 100, 138 56, 104 44 C 82 40, 72 58, 80 68 C 94 66, 100 80, 90 120 Z", "#de7f6c", PTERA_EDGE, 1.6],
    ["M 56 44 C 70 56, 70 90, 70 120 M 104 44 C 90 56, 90 90, 90 120", null, PTERA_EDGE, 2],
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

/* Pozostałe elfy: zbieraczka z koszem, zwiadowca w kapturze i srebrnowłosy zielarz. */

const elfBody = (tunic: string, edge: string, boots: string): readonly Shape[] => [
  ["M 80 92 C 102 92, 114 108, 114 128 L 118 156 Q 80 166, 42 156 L 46 128 C 46 108, 58 92, 80 92 Z", tunic, edge, 1.4],
  ["M 46 133 h 68 v 9 h -68 Z", "#7a5230", "#4c3016", 1.2],
  [ellipse(80, 137.5, 6), "#e0b04a", "#8d6a1f", 1.2],
  ["M 62 156 h 14 v 18 h -20 q -4 -8 6 -10 Z M 84 156 h 14 v 8 q 10 2 6 10 h -20 Z", boots, "#2f2012", 1.4],
];

const elfSleeveL = (tunic: string, edge: string): Shape => ["M 52 108 C 38 112, 30 122, 26 132 L 36 140 C 42 130, 48 124, 58 122 Z", tunic, edge, 1.4];
const elfSleeveR = (tunic: string, edge: string): Shape => ["M 108 108 C 122 112, 130 124, 134 136 L 122 144 C 118 134, 112 126, 102 122 Z", tunic, edge, 1.4];

const elfEars = (skin: string, edge: string): Shape => ["M 50 58 C 36 56, 22 44, 18 34 C 32 36, 46 42, 54 50 Z M 110 58 C 124 56, 138 44, 142 34 C 128 36, 114 42, 106 50 Z", skin, edge, 1.4];
const elfFace = (skin: string, edge: string): Shape => ["M 80 24 C 100 24, 111 40, 111 60 C 111 84, 94 100, 80 102 C 66 100, 49 84, 49 60 C 49 40, 60 24, 80 24 Z", skin, edge, 1.4];
const elfNose = (edge: string): Shape => ["M 80 66 q 3 6 -2 8", null, edge, 1.6];
const elfCheeks: Shape = [`${ellipse(58, 72, 5.5, 3.5)} ${ellipse(102, 72, 5.5, 3.5)}`, "#f0a58c", null, 0, 0.55];

const elfShy = (skin: string, skinEdge: string, tunic: string, edge: string): readonly Shape[] => [
  ["M 44 114 C 38 88, 48 62, 60 54 L 72 64 C 62 72, 58 94, 60 114 Z M 116 114 C 122 88, 112 62, 100 54 L 88 64 C 98 72, 102 94, 100 114 Z", tunic, edge, 1.4],
  [`${ellipse(67, 56, 11.5, 10)} ${ellipse(93, 56, 11.5, 10)}`, skin, skinEdge, 1.4],
  ["M 62 50 v 10 M 68 48 v 12 M 98 50 v 10 M 92 48 v 12", null, skinEdge, 1.4],
];

const RED = "#c4562b";
const RED_EDGE = "#86341a";

const gatherer: Mascot = {
  back: [["M 80 92 C 108 96, 122 134, 124 162 Q 80 150, 36 162 C 38 134, 52 96, 80 92 Z", "#8a4f2e", "#5c3018", 1.4]],
  body: [...elfBody("#b07a3c", "#714a1f", "#5c4a2a"), ["M 58 140 h 44 l 4 18 q -26 8 -52 0 Z", "#efe2c0", "#b59e75", 1.2]],
  armL: [elfSleeveL("#b07a3c", "#714a1f"), [ellipse(29, 137, 7.5), ELF_SKIN, ELF_EDGE, 1.4]],
  armR: [
    elfSleeveR("#b07a3c", "#714a1f"),
    ["M 118 146 C 120 126, 146 126, 148 146", null, "#8a5a30", 4],
    [`${ellipse(126, 144, 6)} ${ellipse(136, 141, 6)} ${ellipse(143, 147, 5)}`, "#8e3fa8", "#5e2575", 1],
    ["M 116 146 h 34 l -5 22 h -24 Z", "#c99a58", "#7a5230", 1.6],
    ["M 119 154 h 28 M 121 161 h 24", null, "#7a5230", 2],
    [ellipse(132, 143, 6.5), ELF_SKIN, ELF_EDGE, 1.4],
  ],
  head: [
    ["M 80 14 C 108 14, 120 36, 116 64 L 44 64 C 40 36, 52 14, 80 14 Z", RED, RED_EDGE, 1.4],
    elfEars(ELF_SKIN, ELF_EDGE),
    elfFace(ELF_SKIN, ELF_EDGE),
    ["M 49 52 C 46 26, 62 16, 80 16 C 98 16, 114 26, 111 52 C 102 44, 92 40, 80 28 C 68 40, 58 44, 49 52 Z", RED, RED_EDGE, 1.4],
    [`${ellipse(47, 70, 8, 10)} ${ellipse(45, 88, 7.5, 9.5)} ${ellipse(44, 104, 6.5, 8.5)} ${ellipse(113, 70, 8, 10)} ${ellipse(115, 88, 7.5, 9.5)} ${ellipse(116, 104, 6.5, 8.5)}`, RED, RED_EDGE, 1.4],
    [`${ellipse(44, 114, 5, 4)} ${ellipse(116, 114, 5, 4)}`, "AGENT", "#fff", 1.2],
    ["M 96 18 C 100 4, 114 2, 122 6 C 118 18, 108 22, 96 18 Z", "#6fae4a", "#44702c", 1.2],
    elfCheeks,
    [`${ellipse(72, 68, 1.3)} ${ellipse(76, 71, 1.3)} ${ellipse(88, 68, 1.3)} ${ellipse(84, 71, 1.3)}`, "#c98a5e"],
    elfNose(ELF_EDGE),
  ],
  eyeRim: ELF_EDGE,
  brows: [["M 59 45 q 8 -6 16 -2 M 101 45 q -8 -6 -16 -2", null, RED_EDGE, 2.2]],
  mouth: [["M 68 81 Q 80 93, 92 81", null, "#7a3b2e", 2.2]],
  mouthOpen: [["M 68 79 Q 80 100, 92 79 Q 80 83, 68 79 Z", "#7a3b2e"]],
  front: [["M 62 98 Q 80 108, 98 98 L 102 108 Q 80 120, 58 108 Z", "AGENT", "#fff", 1.6]],
  shy: elfShy(ELF_SKIN, ELF_EDGE, "#b07a3c", "#714a1f"),
};

const TAN = "#cf9a72";
const TAN_EDGE = "#8d5f3e";
const HOOD = "#3f6b66";
const HOOD_EDGE = "#22423f";

const scout: Mascot = {
  back: [
    ["M 80 84 C 122 88, 138 136, 134 168 L 108 160 L 80 170 L 52 160 L 26 168 C 22 136, 38 88, 80 84 Z", "#2c4c49", HOOD_EDGE, 1.4],
    ["M 40 96 L 20 56 L 30 52 L 48 92 Z", "#6b4a2a", "#3f2a15", 1.2],
    ["M 21 56 L 16 40 M 26 54 L 24 37", null, "#e8dcc0", 2],
    ["M 16 40 l -4 7 l 8 0 Z M 24 37 l -5 6 l 8 2 Z", "AGENT"],
  ],
  body: [...elfBody("#54605a", "#2f3833", "#3f3222"), ["M 52 104 L 110 152 L 104 158 L 48 112 Z", "#6b4a2a", "#3f2a15", 1.2]],
  armL: [elfSleeveL("#54605a", "#2f3833"), [ellipse(29, 137, 7.5), TAN, TAN_EDGE, 1.4]],
  armR: [
    elfSleeveR("#54605a", "#2f3833"),
    ["M 136 80 C 162 108, 162 150, 136 178", null, "#57361a", 5],
    ["M 136 80 L 136 178", null, "#e8dcc0", 1.4],
    [ellipse(131, 142, 7.5), TAN, TAN_EDGE, 1.4],
  ],
  head: [
    ["M 80 4 C 114 8, 124 40, 122 68 C 122 90, 112 102, 104 106 L 56 106 C 48 102, 38 90, 38 68 C 36 40, 46 8, 80 4 Z", HOOD, HOOD_EDGE, 1.6],
    ["M 80 22 C 104 22, 113 40, 113 60 C 113 82, 98 100, 80 102 C 62 100, 47 82, 47 60 C 47 40, 56 22, 80 22 Z", "#22302f"],
    ["M 49 56 C 36 54, 24 46, 16 36 C 30 36, 44 42, 53 48 Z M 111 56 C 124 54, 136 46, 144 36 C 130 36, 116 42, 107 48 Z", TAN, TAN_EDGE, 1.4],
    elfFace(TAN, TAN_EDGE),
    ["M 50 52 C 48 32, 62 24, 80 24 C 98 24, 112 32, 110 52 C 104 42, 98 40, 94 44 C 92 36, 84 34, 76 40 C 70 34, 56 40, 50 52 Z", "#3b2a22", "#1f140f", 1.4],
    ["M 52 30 Q 80 12, 108 30", null, "AGENT", 4],
    ["M 80 4 L 86 -8 L 90 8 Z", HOOD, HOOD_EDGE, 1.4],
    elfNose(TAN_EDGE),
    ["M 96 70 l 8 8 M 99 68 l 8 8", null, "#5f9a5a", 2.4],
  ],
  eyeRim: TAN_EDGE,
  brows: [["M 58 45 L 76 48 M 102 45 L 84 48", null, "#1f140f", 3]],
  mouth: [["M 72 84 Q 82 88, 91 81", null, "#5c2a1c", 2.2]],
  mouthOpen: [["M 70 80 Q 80 96, 90 80 Q 80 84, 70 80 Z", "#5c2a1c"]],
  front: [
    ["M 54 96 Q 80 112, 106 96 L 110 108 Q 80 126, 50 108 Z", HOOD, HOOD_EDGE, 1.4],
    [ellipse(80, 114, 6), "AGENT", "#fff", 1.4],
  ],
  shy: elfShy(TAN, TAN_EDGE, "#54605a", "#2f3833"),
};

const SILVER = "#e4eaf4";
const SILVER_EDGE = "#9aa8c4";
const ROBE = "#5b74b0";
const ROBE_EDGE = "#37497a";

const herbalist: Mascot = {
  back: [["M 80 80 C 114 84, 130 128, 132 172 Q 80 158, 28 172 C 30 128, 46 84, 80 80 Z", "#3f548a", "#28365c", 1.4]],
  body: [
    ["M 80 92 C 102 92, 114 108, 116 128 L 124 172 Q 80 180, 36 172 L 44 128 C 46 108, 58 92, 80 92 Z", ROBE, ROBE_EDGE, 1.4],
    ["M 74 100 h 12 l 4 74 h -20 Z", "#cdd8f2"],
    ["M 46 133 h 68 v 8 h -68 Z", "#c9b06a", "#8d7436", 1.2],
  ],
  armL: [
    elfSleeveL(ROBE, ROBE_EDGE),
    ["M 16 52 C 14 90, 32 130, 22 176", null, "#8a5a30", 5],
    [ellipse(16, 46, 11), "#e8ff9a", null, 0, 0.45],
    [ellipse(16, 46, 5.5), "#f6ffcf", "#a8c04a", 1.4],
    [ellipse(29, 137, 7.5), ELF_SKIN, ELF_EDGE, 1.4],
  ],
  armR: [
    elfSleeveR(ROBE, ROBE_EDGE),
    ["M 127 142 h 9 l 2 -18 h -12 Z", "#f3e6cc", "#b59e75", 1.2],
    ["M 114 126 C 114 104, 150 104, 150 126 Q 132 132, 114 126 Z", "#d94f3d", "#8f2e22", 1.4],
    [`${ellipse(124, 119, 2.6)} ${ellipse(135, 114, 3)} ${ellipse(142, 121, 2.2)}`, "#fff5e0"],
    [ellipse(131, 143, 7.5), ELF_SKIN, ELF_EDGE, 1.4],
  ],
  head: [
    ["M 80 14 C 110 14, 118 40, 118 68 L 124 132 L 102 124 L 100 90 L 60 90 L 58 124 L 36 132 L 42 68 C 42 40, 50 14, 80 14 Z", SILVER, SILVER_EDGE, 1.4],
    elfEars(ELF_SKIN, ELF_EDGE),
    elfFace(ELF_SKIN, ELF_EDGE),
    ["M 49 56 C 46 30, 62 18, 80 18 C 98 18, 114 30, 111 56 C 104 40, 90 34, 80 24 C 70 34, 56 40, 49 56 Z", SILVER, SILVER_EDGE, 1.4],
    ["M 52 34 C 44 30, 46 20, 54 22 C 52 14, 62 10, 66 18 C 68 8, 80 8, 80 16 C 82 8, 94 8, 94 18 C 98 10, 108 14, 106 22 C 114 20, 116 30, 108 34 C 90 22, 70 22, 52 34 Z", "#6fae4a", "#44702c", 1.4],
    [`${ellipse(62, 22, 3.6)} ${ellipse(80, 17, 4.6)} ${ellipse(98, 22, 3.6)}`, "AGENT", "#fff", 1.2],
    elfCheeks,
    elfNose(ELF_EDGE),
  ],
  eyeRim: ELF_EDGE,
  brows: [["M 58 47 q 9 -3 17 1 M 102 47 q -9 -3 -17 1", null, SILVER_EDGE, 3.4]],
  mouth: [["M 72 83 Q 80 88, 88 83", null, "#7a3b2e", 2.2]],
  mouthOpen: [["M 71 81 Q 80 95, 89 81 Q 80 85, 71 81 Z", "#7a3b2e"]],
  front: [["M 58 98 Q 80 112, 102 98 L 108 106 L 80 130 L 52 106 Z", "AGENT", "#fff", 1.6]],
  shy: elfShy(ELF_SKIN, ELF_EDGE, ROBE, ROBE_EDGE),
};

/* Pozostała kompania: grubas z chochlą, chudzielec z latarnią, siwobrody, wąsacz z młotem i łysy z warkoczami. */

const BOOTS = "#4a3020";

/** Tułów o połówkowej szerokości `half` (chudy 26, zwykły 44, gruby 62), pas i buty. */
const dwarfBody = (half: number, tunic: string): readonly Shape[] => [
  [`M 80 90 C ${80 + half * 0.7} 90, ${80 + half} 108, ${80 + half} 132 L ${80 + half * 0.9} 156 L ${80 - half * 0.9} 156 L ${80 - half} 132 C ${80 - half} 108, ${80 - half * 0.7} 90, 80 90 Z`, tunic, "#00000055", 1.4],
  [`M ${80 - half + 2} 138 h ${half * 2 - 4} v 11 h ${4 - half * 2} Z`, LEATHER, "#402812", 1.2],
  ["M 71 135 h 18 v 17 h -18 Z", "#e0b04a", "#8d6a1f", 1.4],
  ["M 76 140 h 8 v 7 h -8 Z", LEATHER],
  ["M 52 156 h 20 v 10 q 0 9 -14 9 h -12 q -4 -10 6 -12 Z M 88 156 h 20 v 7 q 10 2 6 12 h -12 q -14 0 -14 -9 Z", BOOTS, "#2b1a0e", 1.4],
];

/** Ręka od barku (przy `half`) do dłoni w (x, y). */
const dwarfArm = (side: -1 | 1, half: number, x: number, y: number, sleeve: string): readonly Shape[] => [
  [`M ${80 + side * (half - 12)} 108 C ${80 + side * (half + 6)} 114, ${x + side * 6} ${y - 16}, ${x + side * 5} ${y - 4} L ${x - side * 8} ${y + 3} C ${x - side * 6} ${y - 12}, ${80 + side * (half - 8)} 126, ${80 + side * (half - 14)} 122 Z`, sleeve, "#00000055", 1.4],
  [ellipse(x, y, 8.5), SKIN, SKIN_EDGE, 1.4],
];

const dwarfEars: Shape = [`${ellipse(45, 62, 7, 9)} ${ellipse(115, 62, 7, 9)}`, SKIN, SKIN_EDGE, 1.4];
const dwarfFace: Shape = ["M 80 24 C 102 24, 114 40, 114 62 C 114 86, 100 98, 80 98 C 60 98, 46 86, 46 62 C 46 40, 58 24, 80 24 Z", SKIN, SKIN_EDGE, 1.4];

const dwarfShy = (sleeve: string): readonly Shape[] => [
  ["M 40 112 C 34 84, 46 58, 58 52 L 70 62 C 60 70, 56 92, 58 112 Z M 120 112 C 126 84, 114 58, 102 52 L 90 62 C 100 70, 104 92, 102 112 Z", sleeve, "#00000055", 1.4],
  [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, SKIN, SKIN_EDGE, 1.4],
  ["M 60 50 v 11 M 66 48 v 13 M 100 50 v 11 M 94 48 v 13", null, SKIN_EDGE, 1.6],
];

const dwarfMouth = (y: number): { mouth: readonly Shape[]; mouthOpen: readonly Shape[] } => ({
  mouth: [[`M 72 ${y} Q 80 ${y + 5}, 88 ${y}`, null, "#5a1f10", 2.4]],
  mouthOpen: [[`M 70 ${y - 2} Q 80 ${y + 14}, 90 ${y - 2} Q 80 ${y + 2}, 70 ${y - 2} Z`, "#5a1f10"]],
});

const CHESTNUT = "#8a4b22";
const CHESTNUT_EDGE = "#572a0e";

const fatDwarf: Mascot = {
  back: [],
  body: dwarfBody(62, "#7a9a3c"),
  armL: dwarfArm(-1, 62, 16, 140, "#7a9a3c"),
  armR: [
    ["M 140 150 L 148 92", null, "#8a5a30", 5],
    ["M 137 90 C 137 74, 161 74, 161 90 C 156 100, 142 100, 137 90 Z", IRON, IRON_EDGE, 1.4],
    ...dwarfArm(1, 62, 143, 138, "#7a9a3c"),
  ],
  head: [
    dwarfEars,
    ["M 80 16 C 108 16, 120 38, 120 62 C 122 90, 104 104, 80 104 C 56 104, 38 90, 40 62 C 40 38, 52 16, 80 16 Z", SKIN, SKIN_EDGE, 1.4],
    ["M 41 56 C 36 34, 46 26, 50 30 C 50 42, 46 48, 45 60 Z M 119 56 C 124 34, 114 26, 110 30 C 110 42, 114 48, 115 60 Z M 74 18 C 72 4, 82 2, 84 12 C 88 6, 94 10, 88 18 Z", CHESTNUT, CHESTNUT_EDGE, 1.2],
    [`${ellipse(54, 74, 8, 5.5)} ${ellipse(106, 74, 8, 5.5)}`, "#f08a70", null, 0, 0.65],
  ],
  eyeRim: SKIN_EDGE,
  brows: [["M 58 45 q 9 -5 17 0 M 102 45 q -9 -5 -17 0", null, CHESTNUT_EDGE, 3.4]],
  ...dwarfMouth(87),
  front: [
    ["M 42 72 C 30 112, 50 132, 68 130 C 72 140, 88 140, 92 130 C 110 132, 130 112, 118 72 C 112 92, 100 100, 80 101 C 60 100, 48 92, 42 72 Z", CHESTNUT, CHESTNUT_EDGE, 1.6],
    [`${ellipse(52, 126, 7, 9)} ${ellipse(52, 141, 6, 8)} ${ellipse(108, 126, 7, 9)} ${ellipse(108, 141, 6, 8)}`, CHESTNUT, CHESTNUT_EDGE, 1.4],
    [`${ellipse(52, 152, 4.5, 3.5)} ${ellipse(108, 152, 4.5, 3.5)}`, "AGENT", "#fff", 1.2],
    ["M 80 78 C 70 88, 54 90, 46 82 C 54 82, 62 72, 80 72 C 98 72, 106 82, 114 82 C 106 90, 90 88, 80 78 Z", CHESTNUT, CHESTNUT_EDGE, 1.4],
    [ellipse(80, 68, 11.5, 9.5), "#e89a78", SKIN_EDGE, 1.4],
  ],
  shy: dwarfShy("#7a9a3c"),
};

const thinDwarf: Mascot = {
  back: [["M 70 6 C 104 -26, 140 -4, 142 40 C 130 24, 122 22, 112 28 Z", "#7b4b94", "#4c2a5e", 1.4], [ellipse(142, 42, 6), "AGENT", "#fff", 1.2]],
  body: dwarfBody(27, "#7b4b94"),
  armL: dwarfArm(-1, 27, 34, 140, "#7b4b94"),
  armR: [
    ...dwarfArm(1, 27, 128, 118, "#7b4b94"),
    ["M 128 118 v 10", null, IRON_EDGE, 2],
    [ellipse(128, 142, 17), "#ffd96a", null, 0, 0.35],
    ["M 120 132 h 16 l 2 20 h -20 Z", "#ffe9a0", IRON_EDGE, 1.8],
    ["M 117 128 h 22 v 5 h -22 Z M 116 151 h 24 v 5 h -24 Z", IRON, IRON_EDGE, 1.2],
  ],
  head: [
    dwarfEars,
    ["M 80 22 C 98 22, 108 38, 108 60 C 108 84, 94 102, 80 102 C 66 102, 52 84, 52 60 C 52 38, 62 22, 80 22 Z", SKIN, SKIN_EDGE, 1.4],
    ["M 48 40 C 48 16, 62 2, 82 2 C 102 2, 114 18, 112 40 Q 80 26, 48 40 Z", "#7b4b94", "#4c2a5e", 1.6],
    ["M 48 40 Q 80 26, 112 40 L 112 46 Q 80 33, 48 46 Z", "AGENT", "#4c2a5e", 1],
  ],
  eyeRim: SKIN_EDGE,
  brows: [["M 59 46 q 8 -9 17 -3 M 101 46 q -8 -9 -17 -3", null, "#3a2a1a", 2.4]],
  ...dwarfMouth(85),
  front: [
    ["M 72 96 Q 80 100, 88 96 L 82 134 L 78 134 Z", "#3a2a1a", "#1f140a", 1.2],
    ["M 80 76 C 70 80, 60 80, 54 86 C 46 96, 44 112, 30 120 C 40 118, 50 108, 54 96 C 60 84, 72 84, 80 82 C 88 84, 100 84, 106 96 C 110 108, 120 118, 130 120 C 116 112, 114 96, 106 86 C 100 80, 90 80, 80 76 Z", "#3a2a1a", "#1f140a", 1.2],
    ["M 74 60 C 74 70, 70 76, 80 78 C 90 76, 86 70, 86 60", "#e9a67e", SKIN_EDGE, 1.4],
  ],
  shy: dwarfShy("#7b4b94"),
};

const WHITE_BEARD = "#eef0f3";
const WHITE_EDGE = "#a9b0bd";
const CRIMSON = "#a83c34";

const oldDwarf: Mascot = {
  back: [["M 80 6 C 116 8, 130 44, 128 92 L 112 100 L 48 100 L 32 92 C 30 44, 44 8, 80 6 Z", CRIMSON, "#6d211c", 1.6]],
  body: dwarfBody(46, "#8c5a3c"),
  armL: [["M 24 176 L 26 96", null, "#8a5a30", 5], [ellipse(26, 92, 8), "AGENT", "#fff", 1.6], ...dwarfArm(-1, 46, 26, 138, "#8c5a3c")],
  armR: dwarfArm(1, 46, 134, 140, "#8c5a3c"),
  head: [
    dwarfEars,
    dwarfFace,
    ["M 44 50 C 40 20, 60 8, 80 8 C 100 8, 120 20, 116 50 C 108 36, 96 30, 80 30 C 64 30, 52 36, 44 50 Z", CRIMSON, "#6d211c", 1.6],
    ["M 66 36 h 28 M 68 41 h 24", null, "#c98a68", 1.4],
    [`${ellipse(58, 72, 6, 4)} ${ellipse(102, 72, 6, 4)}`, "#f0a58c", null, 0, 0.55],
  ],
  eyeRim: SKIN_EDGE,
  brows: [["M 54 50 C 58 40, 70 40, 77 47 M 106 50 C 102 40, 90 40, 83 47", null, WHITE_BEARD, 5.5]],
  ...dwarfMouth(86),
  front: [
    ["M 46 70 C 36 100, 40 130, 56 152 C 60 142, 66 140, 70 144 C 72 158, 78 166, 80 170 C 82 166, 88 158, 90 144 C 94 140, 100 142, 104 152 C 120 130, 124 100, 114 70 C 108 82, 98 82, 94 78 C 96 90, 90 99, 80 99 C 70 99, 64 90, 66 78 C 62 82, 52 82, 46 70 Z", WHITE_BEARD, WHITE_EDGE, 1.6],
    ["M 58 112 q 4 18 10 28 M 102 112 q -4 18 -10 28 M 80 112 v 36", null, WHITE_EDGE, 1.6],
    ["M 80 76 C 72 86, 56 88, 40 100 C 46 84, 62 72, 80 72 C 98 72, 114 84, 120 100 C 104 88, 88 86, 80 76 Z", WHITE_BEARD, WHITE_EDGE, 1.4],
    [ellipse(80, 68, 8.5, 8), "#e9a67e", SKIN_EDGE, 1.4],
  ],
  shy: dwarfShy("#8c5a3c"),
};

const BLACK_HAIR = "#2e2624";

const whiskerDwarf: Mascot = {
  back: [],
  body: dwarfBody(52, "#4a6a8a"),
  armL: dwarfArm(-1, 52, 22, 144, "#4a6a8a"),
  armR: [
    ["M 140 162 L 146 84", null, "#8a5a30", 6],
    ["M 128 66 h 36 v 24 h -36 Z", IRON, IRON_EDGE, 1.6],
    ...dwarfArm(1, 52, 141, 132, "#4a6a8a"),
  ],
  head: [
    dwarfEars,
    dwarfFace,
    ["M 45 52 C 36 22, 58 6, 74 16 C 76 0, 100 2, 100 14 C 118 10, 124 34, 115 52 C 106 34, 94 32, 80 34 C 66 32, 52 36, 45 52 Z", BLACK_HAIR, "#14100f", 1.4],
    ["M 46 70 C 48 90, 62 100, 80 100 C 98 100, 112 90, 114 70 C 108 80, 100 84, 92 82 C 88 90, 72 90, 68 82 C 60 84, 52 80, 46 70 Z", "#6b5a52", null, 0, 0.45],
    ["M 48 30 Q 80 20, 112 30", null, "AGENT", 5],
  ],
  eyeRim: SKIN_EDGE,
  brows: [["M 57 46 L 76 50 M 103 46 L 84 50", null, BLACK_HAIR, 4.5]],
  ...dwarfMouth(87),
  front: [
    ["M 80 76 C 70 86, 54 90, 44 82 C 36 74, 40 64, 48 66 C 42 70, 46 78, 54 77 C 64 76, 68 71, 80 72 C 92 71, 96 76, 106 77 C 114 78, 118 70, 112 66 C 120 64, 124 74, 116 82 C 106 90, 90 86, 80 76 Z", BLACK_HAIR, "#14100f", 1.4],
    [ellipse(80, 67, 8, 6.5), "#e9a67e", SKIN_EDGE, 1.4],
  ],
  shy: dwarfShy("#4a6a8a"),
};

const SAND_BEARD = "#d9b25c";
const SAND_EDGE = "#9c7a2c";

const baldDwarf: Mascot = {
  back: [],
  body: dwarfBody(36, "#5f7d6e"),
  armL: [
    ["M 28 146 C 10 140, 8 118, 20 108 C 32 116, 36 134, 28 146 Z", IRON, IRON_EDGE, 1.4],
    ...dwarfArm(-1, 36, 30, 144, "#5f7d6e"),
  ],
  armR: [["M 130 160 L 134 104", null, "#8a5a30", 5], ["M 112 108 C 124 92, 146 92, 158 108 C 144 102, 126 102, 112 108 Z", IRON, IRON_EDGE, 1.6], ...dwarfArm(1, 36, 132, 136, "#5f7d6e")],
  head: [
    dwarfEars,
    ["M 80 14 C 104 14, 116 34, 114 62 C 114 86, 100 98, 80 98 C 60 98, 46 86, 46 62 C 44 34, 56 14, 80 14 Z", SKIN, SKIN_EDGE, 1.4],
    ["M 62 26 q 8 -7 18 -6", null, "#fbe0cc", 4],
    ["M 66 15 l 8 9 l -5 4 l 9 8", null, "AGENT", 3],
    ["M 46 66 C 40 58, 42 48, 48 46 L 50 68 Z M 114 66 C 120 58, 118 48, 112 46 L 110 68 Z", SAND_BEARD, SAND_EDGE, 1.2],
    ["M 39 68 a 6 6 0 1 0 1 8 M 121 68 a 6 6 0 1 1 -1 8", null, "#e0b04a", 2.2],
  ],
  eyeRim: SKIN_EDGE,
  brows: [["M 58 47 q 9 -6 18 -2 M 102 47 q -9 -6 -18 -2", null, SAND_EDGE, 3.6]],
  ...dwarfMouth(86),
  front: [
    ["M 62 94 C 66 106, 72 110, 80 110 C 88 110, 94 106, 98 94 C 92 100, 86 100, 80 100 C 74 100, 68 100, 62 94 Z", SAND_BEARD, SAND_EDGE, 1.4],
    [`${ellipse(52, 90, 5, 8)} ${ellipse(49, 104, 4.5, 7.5)} ${ellipse(46, 117, 4, 7)} ${ellipse(108, 90, 5, 8)} ${ellipse(111, 104, 4.5, 7.5)} ${ellipse(114, 117, 4, 7)}`, SAND_BEARD, SAND_EDGE, 1.4],
    [`${ellipse(44, 126, 3.6, 3)} ${ellipse(116, 126, 3.6, 3)}`, "AGENT", "#fff", 1],
    ["M 80 76 C 72 84, 60 86, 52 82 C 60 78, 68 72, 80 72 C 92 72, 100 78, 108 82 C 100 86, 88 84, 80 76 Z", SAND_BEARD, SAND_EDGE, 1.4],
    [ellipse(80, 68, 8, 7), "#e9a67e", SKIN_EDGE, 1.4],
  ],
  shy: dwarfShy("#5f7d6e"),
};

/* ---------- Koty i Psy: wspólna sylwetka siedzącego zwierzaka ---------- */

/** Barwy zwierzaka: sierść, obrys, brzuch i to, co ciemne (oczy, pyszczek, pazury). */
interface Coat {
  fur: string;
  edge: string;
  belly: string;
  dark: string;
}

const PINK = "#f2a0a8";

/** Tułów o połówkowej szerokości `half` i tylne łapy. */
const petBody = ({ fur, edge, belly }: Coat, half = 40): readonly Shape[] => [
  [`M 80 90 C ${80 + half * 0.62} 90, ${80 + half} 114, ${80 + half} 140 C ${80 + half} 162, ${80 + half * 0.6} 170, 80 170 C ${80 - half * 0.6} 170, ${80 - half} 162, ${80 - half} 140 C ${80 - half} 114, ${80 - half * 0.62} 90, 80 90 Z`, fur, edge, 1.4],
  [ellipse(80, 134, half * 0.55, 28), belly],
  [`${ellipse(80 - half * 0.78, 164, 15, 10)} ${ellipse(80 + half * 0.78, 164, 15, 10)}`, fur, edge, 1.4],
  [`M ${80 - half * 0.78 - 5} 170 v -6 m 6 7 v -6 M ${80 + half * 0.78 - 1} 171 v -6 m 6 5 v -6`, null, edge, 1.4],
];

/** Przednia łapa; `paw` to kolor skarpetki. */
const petArm = (side: -1 | 1, { fur, edge }: Coat, paw: string = fur): readonly Shape[] => {
  const x = (d: number) => 80 + side * d;
  return [
    [`M ${x(23)} 112 C ${x(31)} 122, ${x(31)} 148, ${x(28)} 164 C ${x(26)} 174, ${x(9)} 174, ${x(8)} 164 C ${x(9)} 146, ${x(10)} 128, ${x(8)} 116 Z`, fur, edge, 1.4],
    [ellipse(x(18), 167, 10, 7), paw, edge, 1.4],
    [`M ${x(15)} 173 v -6 M ${x(21)} 173 v -6`, null, edge, 1.2],
  ];
};

/** Łapki na oczach. */
const petShy = ({ fur, edge }: Coat, pad: string): readonly Shape[] => [
  ["M 44 116 C 36 90, 42 50, 62 44 C 80 40, 88 58, 78 66 C 68 70, 60 92, 62 114 Z M 116 116 C 124 90, 118 50, 98 44 C 80 40, 72 58, 82 66 C 92 70, 100 92, 98 114 Z", fur, edge, 1.4],
  [`${ellipse(66, 58, 6, 5)} ${ellipse(94, 58, 6, 5)} ${ellipse(59, 49, 2.6)} ${ellipse(67, 47, 2.6)} ${ellipse(74, 50, 2.6)} ${ellipse(86, 50, 2.6)} ${ellipse(93, 47, 2.6)} ${ellipse(101, 49, 2.6)}`, pad],
];

/** Obroża w kolorze agenta z zawieszką. */
const collar = (tag: string): readonly Shape[] => [
  ["M 54 97 Q 80 111, 106 97 L 107 106 Q 80 121, 53 106 Z", "AGENT", "#fff", 1.4],
  [ellipse(80, 118, 6.5), tag, "#8d6a1f", 1.4],
];

/* Koty: rudy pręgowany, syjam, czarno-biały, pers, trikolor i sfinks w sweterku. */

const catTail = ({ fur, edge }: Coat, tip?: string): readonly Shape[] => [
  ["M 108 158 C 150 168, 164 128, 140 108", null, edge, 16],
  ["M 108 158 C 150 168, 164 128, 140 108", null, fur, 13],
  ...(tip ? ([["M 149 118 C 147 114, 144 111, 140 108", null, tip, 13]] as const) : []),
];

const catEars = ({ fur, edge }: Coat, inner: string = PINK): readonly Shape[] => [
  ["M 42 52 C 38 28, 38 12, 42 2 C 54 8, 66 20, 74 32 Z M 118 52 C 122 28, 122 12, 118 2 C 106 8, 94 20, 86 32 Z", fur, edge, 1.4],
  ["M 48 38 C 46 26, 46 18, 47 13 C 54 18, 60 24, 64 30 Z M 112 38 C 114 26, 114 18, 113 13 C 106 18, 100 24, 96 30 Z", inner],
];

const catHead = ({ fur, edge }: Coat): Shape => ["M 80 24 C 106 24, 120 40, 120 60 C 120 66, 126 72, 128 78 L 116 80 C 112 94, 98 101, 80 101 C 62 101, 48 94, 44 80 L 32 78 C 34 72, 40 66, 40 60 C 40 40, 54 24, 80 24 Z", fur, edge, 1.4];

/** Pyszczek, nos i wąsy. */
const catSnout = (muzzle: string, whisker: string, nose: string = PINK): readonly Shape[] => [
  [`${ellipse(71, 79, 11, 8.5)} ${ellipse(89, 79, 11, 8.5)}`, muzzle],
  ["M 74 70 Q 80 68, 86 70 L 80 77 Z", nose, "#a85a66", 1],
  ["M 60 76 L 24 70 M 60 81 L 26 84 M 100 76 L 136 70 M 100 81 L 134 84", null, whisker, 1.2],
];

const catMouth = (dark: string): { mouth: readonly Shape[]; mouthOpen: readonly Shape[] } => ({
  mouth: [["M 80 77 v 5 M 69 83 Q 75 90, 80 82 Q 85 90, 91 83", null, dark, 2]],
  mouthOpen: [
    ["M 69 82 Q 80 104, 91 82 Q 80 86, 69 82 Z", "#7a2e3a", dark, 1.6],
    ["M 74 92 Q 80 88, 86 92 Q 80 99, 74 92 Z", PINK],
    ["M 73 83 l 2 6 l 3 -5 Z M 82 84 l 3 5 l 2 -6 Z", "#fff"],
  ],
});

const GINGER: Coat = { fur: "#e8933f", edge: "#9c5a1c", belly: "#fbe3bd", dark: "#5c2f0e" };

const gingerCat: Mascot = {
  back: [...catTail(GINGER, "#fbe3bd"), ...catEars(GINGER)],
  body: [...petBody(GINGER), ["M 43 128 l 14 4 M 42 142 l 14 2 M 117 128 l -14 4 M 118 142 l -14 2", null, "#b8651f", 4]],
  armL: petArm(-1, GINGER, "#fbe3bd"),
  armR: petArm(1, GINGER, "#fbe3bd"),
  head: [
    catHead(GINGER),
    ["M 80 26 v 17 M 69 27 l 4 14 M 91 27 l -4 14 M 42 62 l 13 3 M 43 71 l 12 0 M 118 62 l -13 3 M 117 71 l -12 0", null, "#b8651f", 4],
    ...catSnout("#fbe3bd", "#fff3dc"),
  ],
  eyeRim: GINGER.edge,
  brows: [["M 58 46 q 8 -5 17 -1 M 102 46 q -8 -5 -17 -1", null, GINGER.dark, 2]],
  ...catMouth(GINGER.dark),
  front: collar("#e0b04a"),
  shy: petShy(GINGER, PINK),
};

const SIAM: Coat = { fur: "#f1e4cc", edge: "#8d7656", belly: "#fbf5e8", dark: "#33241c" };
const SEAL = "#6a4d3c";
const SIAM_POINT: Coat = { ...SIAM, fur: SEAL, edge: "#3f2b20" };

const siameseCat: Mascot = {
  back: [...catTail(SIAM_POINT), ...catEars(SIAM_POINT, "#c98a8a")],
  body: petBody(SIAM, 33),
  armL: petArm(-1, SIAM, SEAL),
  armR: petArm(1, SIAM, SEAL),
  head: [
    catHead(SIAM),
    ["M 80 40 C 94 40, 110 52, 108 70 C 106 86, 94 98, 80 98 C 66 98, 54 86, 52 70 C 50 52, 66 40, 80 40 Z", SEAL, null, 0, 0.95],
    ...catSnout("#8a6a56", "#f1e4cc", "#33241c"),
  ],
  eyeRim: "#3fa6d8",
  brows: [],
  mouth: [["M 80 77 v 5 M 69 83 Q 75 90, 80 82 Q 85 90, 91 83", null, "#f1e4cc", 2]],
  mouthOpen: catMouth(SIAM.dark).mouthOpen,
  front: collar("#c9d1e0"),
  shy: petShy(SIAM_POINT, PINK),
};

const TUX: Coat = { fur: "#4a4e5c", edge: "#262934", belly: "#fafafa", dark: "#14151c" };

const tuxedoCat: Mascot = {
  back: [...catTail(TUX, "#fafafa"), ...catEars(TUX)],
  body: petBody(TUX),
  armL: petArm(-1, TUX, "#fafafa"),
  armR: petArm(1, TUX, "#fafafa"),
  head: [
    catHead(TUX),
    ["M 80 32 C 84 48, 88 60, 100 70 C 110 78, 108 92, 98 96 C 86 102, 74 102, 62 96 C 52 92, 50 78, 60 70 C 72 60, 76 48, 80 32 Z", "#fafafa"],
    ...catSnout("#fafafa", "#d7dbe6"),
  ],
  eyeRim: "#6fae4a",
  brows: [["M 58 46 q 9 -6 17 -2 M 102 46 q -9 -6 -17 -2", null, "#cfd3de", 2]],
  ...catMouth(TUX.dark),
  front: collar("#d94f3d"),
  shy: petShy(TUX, PINK),
};

const PERSIAN: Coat = { fur: "#e9e6ef", edge: "#9a93ad", belly: "#fbfaff", dark: "#453c5c" };

const persianCat: Mascot = {
  back: [
    ["M 110 160 C 128 178, 162 160, 151 128 C 162 118, 148 98, 138 108 C 128 98, 118 112, 126 124 C 134 136, 132 150, 112 146 Z", PERSIAN.fur, PERSIAN.edge, 1.6],
    ...catEars(PERSIAN),
  ],
  body: petBody(PERSIAN, 47),
  armL: petArm(-1, PERSIAN),
  armR: petArm(1, PERSIAN),
  head: [
    ["M 80 20 C 92 14, 104 22, 106 26 C 120 24, 128 36, 124 46 C 138 50, 138 66, 128 70 C 140 80, 130 94, 118 92 C 120 104, 104 112, 96 104 C 90 114, 70 114, 64 104 C 56 112, 40 104, 42 92 C 30 94, 20 80, 32 70 C 22 66, 22 50, 36 46 C 32 36, 40 24, 54 26 C 56 22, 68 14, 80 20 Z", PERSIAN.fur, PERSIAN.edge, 1.6],
    ...catSnout("#fbfaff", "#b9b2cc"),
    [`${ellipse(55, 71, 5, 3.5)} ${ellipse(105, 71, 5, 3.5)}`, "#f7b0bd", null, 0, 0.6],
  ],
  eyeRim: "#d98a3d",
  brows: [["M 58 47 L 76 51 M 102 47 L 84 51", null, PERSIAN.edge, 3]],
  ...catMouth(PERSIAN.dark),
  front: collar("#8fd8ff"),
  shy: petShy(PERSIAN, PINK),
};

const CALICO: Coat = { fur: "#fbf6ee", edge: "#a38f78", belly: "#fff", dark: "#3f2c20" };
const PATCH_RED = "#e08a3a";
const PATCH_BLACK = "#3d3431";

const calicoCat: Mascot = {
  back: [
    ...catTail({ ...CALICO, fur: PATCH_BLACK }, PATCH_RED),
    ...catEars(CALICO),
    ["M 42 52 C 38 28, 38 12, 42 2 C 54 8, 66 20, 74 32 Z", PATCH_RED, CALICO.edge, 1.4],
    ["M 118 52 C 122 28, 122 12, 118 2 C 106 8, 94 20, 86 32 Z", PATCH_BLACK, CALICO.edge, 1.4],
    ["M 48 38 C 46 26, 46 18, 47 13 C 54 18, 60 24, 64 30 Z M 112 38 C 114 26, 114 18, 113 13 C 106 18, 100 24, 96 30 Z", PINK],
  ],
  body: [
    ...petBody(CALICO, 37),
    ["M 48 118 C 60 114, 66 128, 58 138 C 50 144, 44 138, 44 132 C 44 126, 45 122, 48 118 Z", PATCH_RED],
    ["M 106 132 C 114 130, 118 140, 116 150 C 108 156, 98 150, 98 142 Z", PATCH_BLACK],
  ],
  armL: petArm(-1, CALICO),
  armR: petArm(1, CALICO),
  head: [
    catHead(CALICO),
    ["M 46 38 C 54 26, 68 24, 76 26 C 76 40, 70 50, 58 54 C 48 56, 42 50, 46 38 Z", PATCH_RED],
    ["M 88 25 C 102 26, 114 34, 118 48 C 110 56, 98 52, 92 44 Z", PATCH_BLACK],
    ...catSnout("#fff", "#b8a890"),
    [`${ellipse(52, 73, 5, 3.5)} ${ellipse(108, 73, 5, 3.5)}`, "#f7b0bd", null, 0, 0.7],
  ],
  eyeRim: CALICO.edge,
  brows: [["M 59 44 q 8 -8 16 -3 M 101 44 q -8 -8 -16 -3", null, CALICO.dark, 2]],
  ...catMouth(CALICO.dark),
  front: collar("#e0b04a"),
  shy: petShy(CALICO, PINK),
};

const SPHYNX: Coat = { fur: "#e6b8a4", edge: "#a87060", belly: "#f2d3c4", dark: "#5c2f28" };

const sphynxCat: Mascot = {
  back: [
    ["M 108 160 C 146 170, 164 142, 148 122", null, SPHYNX.edge, 8],
    ["M 108 160 C 146 170, 164 142, 148 122", null, SPHYNX.fur, 5.5],
    ["M 46 60 C 20 44, 6 20, 10 -4 C 36 0, 60 16, 74 34 Z M 114 60 C 140 44, 154 20, 150 -4 C 124 0, 100 16, 86 34 Z", SPHYNX.fur, SPHYNX.edge, 1.4],
    ["M 44 42 C 30 32, 20 18, 20 8 C 34 12, 50 20, 60 32 Z M 116 42 C 130 32, 140 18, 140 8 C 126 12, 110 20, 100 32 Z", "#d98a8a"],
  ],
  body: [
    ...petBody(SPHYNX, 30),
    ["M 80 94 C 102 94, 114 112, 112 140 Q 80 152, 48 140 C 46 112, 58 94, 80 94 Z", "AGENT", "#00000055", 1.4],
    ["M 49 132 Q 80 144, 111 132 M 49 140 Q 80 152, 111 140", null, "#fff", 2, 0.7],
  ],
  armL: petArm(-1, SPHYNX),
  armR: petArm(1, SPHYNX),
  head: [
    ["M 80 26 C 102 26, 114 40, 114 58 C 114 66, 122 70, 120 76 C 112 90, 96 101, 80 101 C 64 101, 48 90, 40 76 C 38 70, 46 66, 46 58 C 46 40, 58 26, 80 26 Z", SPHYNX.fur, SPHYNX.edge, 1.4],
    ["M 66 33 q 14 -5 28 0 M 68 38 q 12 -4 24 0", null, SPHYNX.edge, 1.4],
    ...catSnout("#f2d3c4", "#c99a8a", "#c9707a"),
  ],
  eyeRim: "#6a9a3c",
  brows: [],
  ...catMouth(SPHYNX.dark),
  front: [["M 60 96 Q 80 108, 100 96 L 101 103 Q 80 117, 59 103 Z", "#fff", "AGENT", 2]],
  shy: petShy(SPHYNX, "#d98a8a"),
};

/* Psy: labrador, dalmatyńczyk, owczarek, jamnik, pudel i buldog. */

const dogTail = ({ fur, edge }: Coat): readonly Shape[] => [
  ["M 112 152 C 138 150, 150 132, 148 112", null, edge, 14],
  ["M 112 152 C 138 150, 150 132, 148 112", null, fur, 11],
];

const dogHead = ({ fur, edge }: Coat): Shape => ["M 80 22 C 104 22, 118 40, 118 62 C 118 88, 102 102, 80 102 C 58 102, 42 88, 42 62 C 42 40, 56 22, 80 22 Z", fur, edge, 1.4];

/** Zwisające uszy o barwie `skin`. */
const dropEars = (skin: string, edge: string): Shape => ["M 52 30 C 30 24, 16 50, 18 82 C 20 98, 38 98, 44 82 C 48 68, 48 50, 56 38 Z M 108 30 C 130 24, 144 50, 142 82 C 140 98, 122 98, 116 82 C 112 68, 112 50, 104 38 Z", skin, edge, 1.4];

const dogSnout = (muzzle: string, edge: string, nose: string = "#2a1c18"): readonly Shape[] => [
  ["M 80 66 C 96 66, 106 74, 104 86 C 102 96, 92 99, 80 99 C 68 99, 58 96, 56 86 C 54 74, 64 66, 80 66 Z", muzzle, edge, 1.2],
  ["M 70 70 Q 80 64, 90 70 Q 88 79, 80 80 Q 72 79, 70 70 Z", nose],
  [ellipse(76, 70, 2.6, 1.6), "#fff", null, 0, 0.6],
];

const dogMouth = (dark: string): { mouth: readonly Shape[]; mouthOpen: readonly Shape[] } => ({
  mouth: [["M 80 80 v 7 M 68 86 Q 74 93, 80 87 Q 86 93, 92 86", null, dark, 2.2]],
  mouthOpen: [
    ["M 66 85 Q 80 98, 94 85 Q 80 90, 66 85 Z", "#7a2e2a", dark, 1.6],
    ["M 73 90 L 87 90 C 89 104, 84 110, 80 110 C 76 110, 71 104, 73 90 Z", "#ee7c88", "#b84a58", 1.2],
    ["M 80 93 v 11", null, "#b84a58", 1.2],
  ],
});

const LAB: Coat = { fur: "#e8b86a", edge: "#9c7030", belly: "#f8e2b4", dark: "#4a2c10" };

const labrador: Mascot = {
  back: dogTail(LAB),
  body: petBody(LAB, 43),
  armL: petArm(-1, LAB),
  armR: petArm(1, LAB),
  head: [dogHead(LAB), dropEars("#d39c4c", LAB.edge), ...dogSnout("#f8e2b4", "#c9a466")],
  eyeRim: LAB.edge,
  brows: [["M 59 45 q 8 -6 16 -1 M 101 45 q -8 -6 -16 -1", null, LAB.edge, 2.4]],
  ...dogMouth(LAB.dark),
  front: collar("#e0b04a"),
  shy: petShy(LAB, "#c98a5e"),
};

const DALMA: Coat = { fur: "#fbfbf8", edge: "#8f9199", belly: "#fff", dark: "#22242c" };
const SPOT = "#2b2d36";

const dalmatian: Mascot = {
  back: dogTail(DALMA),
  body: [
    ...petBody(DALMA, 33),
    [`${ellipse(56, 124, 5, 6)} ${ellipse(104, 118, 4, 4)} ${ellipse(102, 146, 6, 5)} ${ellipse(60, 150, 3.5)} ${ellipse(54, 166, 3)} ${ellipse(110, 162, 3.5)}`, SPOT],
  ],
  armL: [...petArm(-1, DALMA), [`${ellipse(60, 134, 3)} ${ellipse(64, 154, 2.6)}`, SPOT]],
  armR: [...petArm(1, DALMA), [`${ellipse(99, 130, 3)} ${ellipse(97, 150, 3.4)}`, SPOT]],
  head: [
    dogHead(DALMA),
    [`${ellipse(94, 52, 14, 13)} ${ellipse(62, 34, 4)} ${ellipse(52, 70, 3.5)} ${ellipse(72, 29, 2.6)} ${ellipse(106, 80, 3)}`, SPOT],
    dropEars(SPOT, "#12131a"),
    [`${ellipse(26, 66, 3)} ${ellipse(135, 58, 3.4)}`, "#fbfbf8"],
    ...dogSnout("#fff", "#c3c5cc"),
    [`${ellipse(66, 86, 1.4)} ${ellipse(70, 90, 1.4)} ${ellipse(92, 88, 1.4)}`, SPOT],
  ],
  eyeRim: DALMA.edge,
  brows: [["M 59 45 q 8 -6 16 -1", null, SPOT, 2.4]],
  ...dogMouth(DALMA.dark),
  front: collar("#d94f3d"),
  shy: petShy(DALMA, "#e6a0a8"),
};

const GSD: Coat = { fur: "#c8873f", edge: "#6e4418", belly: "#eac48a", dark: "#2a1a0c" };
const SADDLE = "#3a2e28";

const shepherd: Mascot = {
  back: [
    ["M 110 150 C 134 160, 158 146, 160 118 C 148 134, 130 136, 116 126 Z", SADDLE, "#1f1714", 1.4],
    ["M 44 48 C 32 24, 32 4, 40 -14 C 56 -2, 68 14, 74 30 Z M 116 48 C 128 24, 128 4, 120 -14 C 104 -2, 92 14, 86 30 Z", SADDLE, "#1f1714", 1.4],
    ["M 47 30 C 42 18, 42 8, 44 0 C 52 8, 60 18, 64 28 Z M 113 30 C 118 18, 118 8, 116 0 C 108 8, 100 18, 96 28 Z", "#d9a06a"],
  ],
  body: [...petBody(GSD), ["M 80 90 C 104 90, 118 112, 120 136 C 108 124, 96 114, 80 114 C 64 114, 52 124, 40 136 C 42 112, 56 90, 80 90 Z", SADDLE]],
  armL: petArm(-1, GSD),
  armR: petArm(1, GSD),
  head: [
    dogHead(GSD),
    ["M 80 22 C 96 22, 110 32, 115 46 C 102 40, 92 44, 88 54 C 84 46, 82 40, 80 34 C 78 40, 76 46, 72 54 C 68 44, 58 40, 45 46 C 50 32, 64 22, 80 22 Z", SADDLE],
    ...dogSnout(SADDLE, "#1f1714", "#0e0a08"),
  ],
  eyeRim: GSD.edge,
  brows: [["M 58 44 q 8 -6 17 -1 M 102 44 q -8 -6 -17 -1", null, "#eac48a", 3.4]],
  mouth: [["M 80 80 v 7 M 68 86 Q 74 93, 80 87 Q 86 93, 92 86", null, "#eac48a", 2.2]],
  mouthOpen: dogMouth(GSD.dark).mouthOpen,
  front: collar("#c9d1e0"),
  shy: petShy(GSD, "#5c4030"),
};

const DOXIE: Coat = { fur: "#a3552a", edge: "#5e2a10", belly: "#d98e52", dark: "#2a1006" };

/** Długi tułów jamnika ciągnie się w bok, na krótkich łapach. */
const dachshund: Mascot = {
  back: [
    ["M 140 132 C 154 128, 158 116, 154 102", null, DOXIE.edge, 9],
    ["M 140 132 C 154 128, 158 116, 154 102", null, DOXIE.fur, 6.5],
    ["M 90 122 C 118 114, 144 118, 150 136 C 156 154, 144 162, 128 160 L 90 160 Z", DOXIE.fur, DOXIE.edge, 1.4],
    ["M 126 154 h 13 v 14 q 6 6 -4 7 h -9 Z M 141 150 h 10 l 1 16 q 6 6 -4 7 h -8 Z", DOXIE.fur, DOXIE.edge, 1.4],
  ],
  body: petBody(DOXIE, 30),
  armL: petArm(-1, DOXIE, "#d98e52"),
  armR: petArm(1, DOXIE, "#d98e52"),
  head: [
    ["M 80 22 C 100 22, 112 38, 112 60 C 112 88, 98 104, 80 104 C 62 104, 48 88, 48 60 C 48 38, 60 22, 80 22 Z", DOXIE.fur, DOXIE.edge, 1.4],
    ["M 54 28 C 32 26, 20 58, 22 100 C 24 118, 44 116, 48 98 C 52 76, 48 54, 60 38 Z M 106 28 C 128 26, 140 58, 138 100 C 136 118, 116 116, 112 98 C 108 76, 112 54, 100 38 Z", "#7c3a18", DOXIE.edge, 1.4],
    ...dogSnout("#d98e52", "#a35a2a"),
  ],
  eyeRim: DOXIE.edge,
  brows: [[`${ellipse(66, 43, 4.5, 2.6)} ${ellipse(94, 43, 4.5, 2.6)}`, "#d98e52"]],
  ...dogMouth(DOXIE.dark),
  front: collar("#e0b04a"),
  shy: petShy(DOXIE, "#d98e52"),
};

const POODLE: Coat = { fur: "#f0ebe4", edge: "#a2968a", belly: "#fbf8f3", dark: "#453830" };

/** Kędziory: wspólny obrys całej kępy, bez kresek między kółkami. */
const fluff = (path: string): readonly Shape[] => [
  [path, POODLE.fur, POODLE.edge, 2.8],
  [path, POODLE.fur],
];

const poodle: Mascot = {
  back: [
    ["M 110 148 C 132 140, 140 126, 142 114", null, POODLE.edge, 7],
    ...fluff(`${ellipse(144, 104, 13)} ${ellipse(134, 112, 9)} ${ellipse(154, 112, 9)}`),
  ],
  body: [
    ...petBody(POODLE, 28),
    ...fluff(`${ellipse(62, 108, 12)} ${ellipse(80, 114, 14)} ${ellipse(98, 108, 12)} ${ellipse(80, 98, 12)}`),
  ],
  armL: [...petArm(-1, POODLE), ...fluff(`${ellipse(54, 156, 8)} ${ellipse(64, 154, 9)} ${ellipse(72, 158, 7)}`)],
  armR: [...petArm(1, POODLE), ...fluff(`${ellipse(106, 156, 8)} ${ellipse(96, 154, 9)} ${ellipse(88, 158, 7)}`)],
  head: [
    ["M 80 28 C 98 28, 108 42, 108 60 C 108 86, 96 100, 80 100 C 64 100, 52 86, 52 60 C 52 42, 62 28, 80 28 Z", POODLE.fur, POODLE.edge, 1.4],
    ...fluff(`${ellipse(40, 54, 13)} ${ellipse(36, 72, 15)} ${ellipse(42, 90, 12)} ${ellipse(120, 54, 13)} ${ellipse(124, 72, 15)} ${ellipse(118, 90, 12)}`),
    ...fluff(`${ellipse(62, 22, 14)} ${ellipse(98, 22, 14)} ${ellipse(70, 8, 13)} ${ellipse(90, 8, 13)} ${ellipse(80, 22, 16)} ${ellipse(80, -4, 11)}`),
    ["M 66 30 Q 80 20, 94 30 L 104 14 L 90 18 L 80 30 L 70 18 L 56 14 Z", "AGENT", "#fff", 1.2],
    ...dogSnout("#fbf8f3", "#cfc4b8"),
    [`${ellipse(57, 74, 4.5, 3)} ${ellipse(103, 74, 4.5, 3)}`, "#f7b0bd", null, 0, 0.7],
  ],
  eyeRim: POODLE.edge,
  brows: [["M 60 47 l -3 -5 M 66 47 l -1 -6 M 100 47 l 3 -5 M 94 47 l 1 -6", null, POODLE.dark, 1.8]],
  ...dogMouth(POODLE.dark),
  front: collar("#f29ac0"),
  shy: petShy(POODLE, "#e6a0a8"),
};

const BULL: Coat = { fur: "#d9c3a6", edge: "#8a6c4c", belly: "#f6ecdc", dark: "#3a2414" };

const bulldog: Mascot = {
  back: [["M 124 146 q 20 -2 18 -18 q -8 10 -22 8 Z", BULL.fur, BULL.edge, 1.4]],
  body: petBody(BULL, 56),
  armL: [["M 44 108 C 22 118, 16 144, 22 164 C 22 176, 48 176, 50 164 C 46 144, 52 128, 60 118 Z", BULL.fur, BULL.edge, 1.4], ["M 30 174 v -7 M 40 174 v -7", null, BULL.edge, 1.4]],
  armR: [["M 116 108 C 138 118, 144 144, 138 164 C 138 176, 112 176, 110 164 C 114 144, 108 128, 100 118 Z", BULL.fur, BULL.edge, 1.4], ["M 120 174 v -7 M 130 174 v -7", null, BULL.edge, 1.4]],
  head: [
    ["M 80 28 C 110 28, 126 40, 126 60 C 126 70, 134 80, 130 94 C 124 110, 104 104, 96 100 C 88 106, 72 106, 64 100 C 56 104, 36 110, 30 94 C 26 80, 34 70, 34 60 C 34 40, 50 28, 80 28 Z", BULL.fur, BULL.edge, 1.4],
    ["M 52 32 C 38 18, 22 22, 20 44 C 30 40, 36 44, 40 52 Z M 108 32 C 122 18, 138 22, 140 44 C 130 40, 124 44, 120 52 Z", "#a8805a", BULL.edge, 1.4],
    ["M 94 38 C 110 36, 120 48, 116 62 C 108 72, 92 68, 88 58 C 86 48, 88 40, 94 38 Z", "#a8805a"],
    ["M 80 64 C 100 64, 118 76, 118 92 C 112 102, 94 98, 80 90 C 66 98, 48 102, 42 92 C 42 76, 60 64, 80 64 Z", "#f6ecdc", BULL.edge, 1.4],
    ["M 70 68 Q 80 63, 90 68 Q 89 77, 80 78 Q 71 77, 70 68 Z", "#2a1c18"],
    ["M 64 44 q 16 -6 32 0", null, BULL.edge, 2],
  ],
  eyeRim: BULL.edge,
  brows: [["M 57 48 L 76 47 M 103 48 L 84 47", null, BULL.edge, 3]],
  mouth: [
    ["M 80 78 v 9 M 58 96 Q 80 82, 102 96", null, BULL.dark, 2.2],
    ["M 66 91 l 2 -8 l 5 6 Z M 94 91 l -2 -8 l -5 6 Z", "#fff", "#c9bda8", 0.8],
  ],
  mouthOpen: dogMouth(BULL.dark).mouthOpen,
  front: [
    ["M 50 100 Q 80 118, 110 100 L 111 111 Q 80 131, 49 111 Z", "AGENT", "#fff", 1.4],
    [`${ellipse(58, 110, 2.4)} ${ellipse(69, 117, 2.4)} ${ellipse(91, 117, 2.4)} ${ellipse(102, 110, 2.4)}`, "#e8edf4"],
    [ellipse(80, 128, 7), "#e0b04a", "#8d6a1f", 1.4],
  ],
  shy: petShy(BULL, "#b08a68"),
};

/** Mysz z profilu (przód w prawo): obrys grzbietu i ucho w barwie agenta. */
const mouse = (fur: string, edge: string): readonly Shape[] => [
  ["M -14 5 C -24 8, -22 -6, -30 -4 C -36 -2, -34 6, -40 6", null, "#d98a92", 2.2],
  ["M -8 9 l -4 5 M 6 9 l 3 5", null, "#d98a92", 2.6],
  ["M -17 5 C -17 -9, -2 -12, 8 -7 C 14 -5, 19 0, 23 5 C 17 9, 10 11, 0 11 C -10 11, -17 10, -17 5 Z", fur, "AGENT", 2.2],
  [ellipse(5, -8, 6.5), fur, edge, 1.4],
  [ellipse(5, -8, 3.4), "#f2a0a8"],
  [ellipse(13, -1, 1.8), "#17181f"],
  [ellipse(23, 5, 2), "#e86f80"],
  ["M 19 4 l 6 -5 M 19 6 l 8 0", null, edge, 0.8],
];

const BONE_PATH = "M -10 -5 L 10 -5 C 10 -13, 21 -13, 20 -5 C 26 -4, 26 4, 20 5 C 21 13, 10 13, 10 5 L -10 5 C -10 13, -21 13, -20 5 C -26 4, -26 -4, -20 -5 C -21 -13, -10 -13, -10 -5 Z";

const BONE: readonly Shape[] = [
  [BONE_PATH, "#f8f1dc", "AGENT", 2.4],
  ["M -14 -2 C -6 -3, 4 -3, 12 -2", null, "#fff", 2],
];

const HAM_BONE: readonly Shape[] = [
  [BONE_PATH, "#f8f1dc", "#a59a7c", 1.6],
  ["M -11 -3 C -12 -15, 10 -17, 13 -5 C 16 6, 8 15, -2 13 C -12 12, -10 5, -11 -3 Z", "#b85a48", "AGENT", 2.4],
  [`${ellipse(-3, -6, 3, 2)} ${ellipse(5, 4, 2.4, 1.6)}`, "#e0998a"],
];

const BISCUIT: readonly Shape[] = [
  [BONE_PATH, "#d99a4e", "AGENT", 2.4],
  [`${ellipse(-12, 0, 1.6)} ${ellipse(-4, 0, 1.6)} ${ellipse(4, 0, 1.6)} ${ellipse(12, 0, 1.6)}`, "#8f5a22"],
];

/* ---------- Święta: Mikołaj, renifer, bałwan, piernik, elf i choinka ---------- */

const XRED = "#c8323c";
const XRED_EDGE = "#86202a";
const SNOW = "#f8f9fc";
const SNOW_EDGE = "#a9b6cc";
const XGREEN = "#2f7d4f";
const XGREEN_EDGE = "#1c5233";
const GOLD = "#f0c04a";
const GOLD_EDGE = "#a87c1c";

/** Buty pod tułowiem (Mikołaj, elf). */
const winterBoots = (fill: string, edge: string): Shape => ["M 52 158 h 22 v 10 q 0 8 -14 8 h -12 q -4 -10 4 -12 Z M 86 158 h 22 v 6 q 8 2 4 12 h -12 q -14 0 -14 -8 Z", fill, edge, 1.4];

const santa: Mascot = {
  back: [["M 112 92 C 146 92, 152 124, 146 150 C 136 162, 118 156, 114 142 Z", "#8a5a34", "#57361c", 1.6], ["M 120 96 l 10 -12 l 14 6 l -8 12 Z", XGREEN, XGREEN_EDGE, 1.2]],
  body: [
    ["M 80 88 C 112 88, 128 112, 126 140 L 122 160 L 38 160 L 34 140 C 32 112, 48 88, 80 88 Z", XRED, XRED_EDGE, 1.4],
    ["M 38 154 h 84 v 10 h -84 Z", SNOW, SNOW_EDGE, 1.2],
    ["M 74 92 h 12 v 62 h -12 Z", SNOW, SNOW_EDGE, 1],
    ["M 36 134 h 88 v 12 h -88 Z", "#2c2a33", "#15141a", 1],
    ["M 70 131 h 20 v 18 h -20 Z", GOLD, GOLD_EDGE, 1.6],
    ["M 75 136 h 10 v 8 h -10 Z", "AGENT", "#fff", 1],
    winterBoots("#2c2a33", "#15141a"),
  ],
  armL: [["M 46 108 C 30 114, 22 130, 22 142 L 38 148 C 40 136, 46 128, 56 122 Z", XRED, XRED_EDGE, 1.4], [ellipse(30, 148, 11, 9), XGREEN, XGREEN_EDGE, 1.4], ["M 20 138 l 20 7", null, SNOW, 7]],
  armR: [["M 114 108 C 130 114, 138 130, 138 142 L 122 148 C 120 136, 114 128, 104 122 Z", XRED, XRED_EDGE, 1.4], [ellipse(130, 148, 11, 9), XGREEN, XGREEN_EDGE, 1.4], ["M 140 138 l -20 7", null, SNOW, 7]],
  head: [
    ["M 80 26 C 102 26, 114 42, 114 62 C 114 86, 100 98, 80 98 C 60 98, 46 86, 46 62 C 46 42, 58 26, 80 26 Z", "#f2c4a0", "#b47c55", 1.4],
    [`${ellipse(57, 72, 6.5, 4.5)} ${ellipse(103, 72, 6.5, 4.5)}`, "#f08a70", null, 0, 0.65],
    ["M 42 38 C 46 6, 78 -18, 110 -4 C 130 4, 140 22, 140 40 C 130 28, 122 26, 116 38 Z", XRED, XRED_EDGE, 1.6],
    [ellipse(140, 45, 10), SNOW, SNOW_EDGE, 1.4],
    ["M 40 36 C 60 24, 100 24, 120 36 C 122 42, 120 46, 116 48 C 98 40, 62 40, 44 48 C 40 46, 38 42, 40 36 Z", SNOW, SNOW_EDGE, 1.4],
  ],
  eyeRim: "#b47c55",
  brows: [["M 57 46 q 9 -6 18 -1 M 103 46 q -9 -6 -18 -1", null, "#fff", 4.5]],
  mouth: [["M 72 88 Q 80 93, 88 88", null, "#7a2e2a", 2.6]],
  mouthOpen: [["M 70 86 Q 80 104, 90 86 Q 80 90, 70 86 Z", "#7a2e2a", "#5a1f1c", 1.4]],
  front: [
    ["M 46 70 C 36 100, 46 112, 56 112 C 56 124, 70 128, 76 120 C 78 132, 92 130, 94 120 C 106 128, 116 118, 108 108 C 122 106, 122 92, 114 70 C 108 90, 98 96, 80 96 C 62 96, 52 90, 46 70 Z", SNOW, SNOW_EDGE, 1.6],
    ["M 72 88 Q 80 93, 88 88", null, "#7a2e2a", 2.6],
    ["M 80 80 C 70 90, 58 90, 50 82 C 58 84, 64 74, 80 74 C 96 74, 102 84, 110 82 C 102 90, 90 90, 80 80 Z", SNOW, SNOW_EDGE, 1.4],
    [ellipse(80, 72, 8, 7), "#e8927a", "#b47c55", 1.2],
  ],
  shy: [
    ["M 40 112 C 34 84, 46 58, 58 52 L 70 62 C 60 70, 56 92, 58 112 Z M 120 112 C 126 84, 114 58, 102 52 L 90 62 C 100 70, 104 92, 102 112 Z", XRED, XRED_EDGE, 1.4],
    [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, XGREEN, XGREEN_EDGE, 1.4],
  ],
};

const FAWN = "#a8713f";
const FAWN_EDGE = "#6b4220";
const ANTLER = "#d8b47a";

const reindeer: Mascot = {
  back: [
    ["M 52 40 C 30 34, 22 16, 26 -2 M 30 14 L 12 6 M 38 28 L 22 28 M 108 40 C 130 34, 138 16, 134 -2 M 130 14 L 148 6 M 122 28 L 138 28", null, "#7a5a30", 9],
    ["M 52 40 C 30 34, 22 16, 26 -2 M 30 14 L 12 6 M 38 28 L 22 28 M 108 40 C 130 34, 138 16, 134 -2 M 130 14 L 148 6 M 122 28 L 138 28", null, ANTLER, 5],
    [ellipse(122, 128, 9, 7), SNOW, SNOW_EDGE, 1.2],
  ],
  body: [
    ["M 80 92 C 108 92, 122 112, 120 136 C 118 158, 102 164, 80 164 C 58 164, 42 158, 40 136 C 38 112, 52 92, 80 92 Z", FAWN, FAWN_EDGE, 1.4],
    [ellipse(80, 134, 20, 24), "#f0dcbb"],
    ["M 52 152 h 20 v 16 h -20 Z M 88 152 h 20 v 16 h -20 Z", FAWN, FAWN_EDGE, 1.4],
    ["M 50 166 h 24 v 9 h -24 Z M 86 166 h 24 v 9 h -24 Z", "#3a2a20", "#1e140e", 1.2],
  ],
  armL: [["M 48 110 C 36 116, 30 130, 30 142 L 42 144 C 44 134, 48 126, 58 120 Z", FAWN, FAWN_EDGE, 1.4], [ellipse(36, 146, 8, 6), "#3a2a20", "#1e140e", 1.2]],
  armR: [["M 112 110 C 124 116, 130 130, 130 142 L 118 144 C 116 134, 112 126, 102 120 Z", FAWN, FAWN_EDGE, 1.4], [ellipse(124, 146, 8, 6), "#3a2a20", "#1e140e", 1.2]],
  head: [
    ["M 50 50 C 34 48, 22 38, 22 28 C 36 26, 50 34, 58 42 Z M 110 50 C 126 48, 138 38, 138 28 C 124 26, 110 34, 102 42 Z", FAWN, FAWN_EDGE, 1.4],
    ["M 80 28 C 104 28, 114 46, 112 64 C 110 78, 106 98, 80 104 C 54 98, 50 78, 48 64 C 46 46, 56 28, 80 28 Z", FAWN, FAWN_EDGE, 1.4],
    [ellipse(80, 84, 24, 18), "#f0dcbb"],
    ["M 72 28 C 74 18, 80 16, 82 24 C 86 18, 92 20, 88 30 Z", FAWN, FAWN_EDGE, 1.2],
    [ellipse(80, 75, 10, 9), "#e23b3b", "#8f1c1c", 1.4],
    [ellipse(77, 72, 3, 2.4), "#ffd0d0"],
    [`${ellipse(56, 72, 5, 3.5)} ${ellipse(104, 72, 5, 3.5)}`, "#f08a70", null, 0, 0.55],
  ],
  eyeRim: FAWN_EDGE,
  brows: [["M 59 45 q 8 -5 16 -1 M 101 45 q -8 -5 -16 -1", null, FAWN_EDGE, 2.4]],
  mouth: [["M 70 92 Q 80 98, 90 92", null, FAWN_EDGE, 2.2]],
  mouthOpen: [["M 70 91 Q 80 108, 90 91 Q 80 95, 70 91 Z", "#7a2e2a", FAWN_EDGE, 1.4]],
  front: [
    ["M 56 98 Q 80 112, 104 98 L 104 110 Q 80 124, 56 110 Z", "AGENT", "#fff", 1.6],
    [ellipse(80, 122, 7), GOLD, GOLD_EDGE, 1.4],
    ["M 76 123 h 8 M 80 123 v 5", null, GOLD_EDGE, 1.6],
  ],
  shy: [
    ["M 44 116 C 34 90, 46 62, 58 52 L 72 62 C 62 70, 56 92, 60 116 Z M 116 116 C 126 90, 114 62, 102 52 L 88 62 C 98 70, 104 92, 100 116 Z", FAWN, FAWN_EDGE, 1.4],
    [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, "#3a2a20", "#1e140e", 1.4],
  ],
};

const snowman: Mascot = {
  back: [],
  body: [
    [ellipse(80, 138, 44, 37), SNOW, SNOW_EDGE, 1.6],
    [`${ellipse(80, 122, 4.5)} ${ellipse(80, 138, 4.5)} ${ellipse(80, 154, 4.5)}`, "#2c2a33"],
  ],
  armL: [["M 44 122 L 20 104 M 28 110 L 14 114 M 28 110 L 26 96", null, "#7a5230", 5]],
  armR: [["M 116 122 L 140 104 M 132 110 L 146 114 M 132 110 L 134 96", null, "#7a5230", 5]],
  head: [
    [ellipse(80, 64, 36, 38), SNOW, SNOW_EDGE, 1.6],
    ["M 56 32 L 60 -4 L 100 -4 L 104 32 Z", "#2c2a33", "#15141a", 1.6],
    ["M 58 20 h 44 v 9 h -44 Z", "AGENT", "#fff", 1],
    ["M 42 30 h 76 v 7 h -76 Z", "#2c2a33", "#15141a", 1.4],
    [`${ellipse(94, 22, 4.5)} ${ellipse(102, 18, 4.5)}`, XRED],
    [`${ellipse(58, 74, 6, 4)} ${ellipse(102, 74, 6, 4)}`, "#f29a9a", null, 0, 0.6],
    ["M 78 66 L 112 76 L 78 78 Z", "#f0892c", "#b35a12", 1.4],
  ],
  eyeRim: "#4a5262",
  brows: [["M 60 45 q 7 -4 14 -1 M 100 45 q -7 -4 -14 -1", null, "#4a5262", 2.2]],
  mouth: [[`${ellipse(64, 85, 2.6)} ${ellipse(72, 90, 2.6)} ${ellipse(81, 92, 2.6)} ${ellipse(90, 90, 2.6)} ${ellipse(97, 85, 2.6)}`, "#2c2a33"]],
  mouthOpen: [["M 66 84 Q 80 104, 96 84 Q 80 90, 66 84 Z", "#2c2a33"]],
  front: [
    ["M 50 90 Q 80 108, 110 90 L 110 104 Q 80 122, 50 104 Z", "AGENT", "#fff", 1.6],
    ["M 96 106 L 112 104 L 116 140 L 100 140 Z", "AGENT", "#fff", 1.6],
    ["M 102 140 v 8 M 108 140 v 8 M 114 140 v 8", null, "#fff", 2],
  ],
  shy: [
    ["M 44 124 L 62 66 M 116 124 L 98 66", null, "#7a5230", 6],
    [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, XGREEN, XGREEN_EDGE, 1.4],
  ],
};

const DOUGH = "#c98a45";
const DOUGH_EDGE = "#8a5520";

const gingerbread: Mascot = {
  back: [],
  body: [["M 62 92 L 98 92 C 104 112, 112 130, 112 140 L 124 166 C 128 180, 104 182, 98 170 L 80 148 L 62 170 C 56 182, 32 180, 36 166 L 48 140 C 48 130, 56 112, 62 92 Z", DOUGH, DOUGH_EDGE, 1.8],
    [`${ellipse(80, 114, 5)} ${ellipse(80, 132, 5)}`, XRED, SNOW, 1.4],
    ["M 40 160 q 6 5 12 0 t 12 2 M 96 162 q 6 -5 12 0 t 12 -2", null, SNOW, 3],
  ],
  armL: [["M 62 104 C 46 100, 24 108, 20 120 C 18 134, 34 138, 42 130 L 60 124 Z", DOUGH, DOUGH_EDGE, 1.8], ["M 28 114 q 6 6 2 14", null, SNOW, 3]],
  armR: [["M 98 104 C 114 100, 136 108, 140 120 C 142 134, 126 138, 118 130 L 100 124 Z", DOUGH, DOUGH_EDGE, 1.8], ["M 132 114 q -6 6 -2 14", null, SNOW, 3]],
  head: [
    [ellipse(80, 60, 40, 40), DOUGH, DOUGH_EDGE, 1.8],
    ["M 48 38 q 8 -10 16 -6 t 16 -6 t 16 4 t 16 8", null, SNOW, 4],
    [`${ellipse(56, 74, 6.5, 4.5)} ${ellipse(104, 74, 6.5, 4.5)}`, "#f06a6a", null, 0, 0.6],
  ],
  eyeRim: DOUGH_EDGE,
  brows: [["M 59 45 q 8 -5 16 -1 M 101 45 q -8 -5 -16 -1", null, SNOW, 3]],
  mouth: [["M 66 80 Q 80 92, 94 80", null, SNOW, 3.4]],
  mouthOpen: [["M 66 78 Q 80 100, 94 78 Q 80 84, 66 78 Z", "#7a2e2a", SNOW, 2.4]],
  front: [["M 80 100 L 58 90 L 58 112 Z M 80 100 L 102 90 L 102 112 Z", "AGENT", "#fff", 1.6], [ellipse(80, 101, 6), "AGENT", "#fff", 1.6]],
  shy: [
    ["M 44 118 C 36 94, 46 62, 58 52 L 72 62 C 62 70, 58 94, 62 118 Z M 116 118 C 124 94, 114 62, 102 52 L 88 62 C 98 70, 102 94, 98 118 Z", DOUGH, DOUGH_EDGE, 1.8],
    [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, DOUGH, DOUGH_EDGE, 1.8],
  ],
};

const helper: Mascot = {
  back: [],
  body: [
    ["M 80 92 C 104 92, 114 112, 114 134 L 120 156 L 40 156 L 46 134 C 46 112, 56 92, 80 92 Z", XGREEN, XGREEN_EDGE, 1.4],
    ["M 40 156 l 10 12 l 10 -12 l 10 12 l 10 -12 l 10 12 l 10 -12 l 10 12 l 10 -12 Z", XGREEN, XGREEN_EDGE, 1.2],
    ["M 47 136 h 66 v 9 h -66 Z", XRED, XRED_EDGE, 1],
    ["M 72 133 h 16 v 15 h -16 Z", GOLD, GOLD_EDGE, 1.4],
    ["M 58 164 h 14 v 8 C 60 176, 44 180, 38 168 C 46 170, 52 168, 58 164 Z M 88 164 h 14 C 108 168, 114 170, 122 168 C 116 180, 100 176, 88 172 Z", XRED, XRED_EDGE, 1.4],
    [`${ellipse(38, 167, 4)} ${ellipse(122, 167, 4)}`, GOLD, GOLD_EDGE, 1],
  ],
  armL: [["M 52 108 C 38 112, 30 122, 26 134 L 38 140 C 44 130, 48 124, 58 122 Z", XGREEN, XGREEN_EDGE, 1.4], [ellipse(30, 142, 8), "#f6d5b3", "#bd8c66", 1.4]],
  armR: [["M 108 108 C 122 112, 130 122, 134 134 L 122 140 C 116 130, 112 124, 102 122 Z", XGREEN, XGREEN_EDGE, 1.4], [ellipse(130, 142, 8), "#f6d5b3", "#bd8c66", 1.4]],
  head: [
    ["M 50 58 C 36 56, 22 44, 18 34 C 32 36, 46 42, 54 50 Z M 110 58 C 124 56, 138 44, 142 34 C 128 36, 114 42, 106 50 Z", "#f6d5b3", "#bd8c66", 1.4],
    ["M 80 28 C 100 28, 111 42, 111 62 C 111 84, 94 100, 80 102 C 66 100, 49 84, 49 62 C 49 42, 60 28, 80 28 Z", "#f6d5b3", "#bd8c66", 1.4],
    [`${ellipse(58, 74, 6, 4)} ${ellipse(102, 74, 6, 4)}`, "#f0a58c", null, 0, 0.6],
    ["M 48 44 C 56 10, 70 -10, 92 -14 C 106 -16, 124 -6, 134 10 C 118 4, 108 8, 104 16 L 112 44 C 92 34, 68 34, 48 44 Z", "AGENT", "#fff", 1.4],
    [ellipse(134, 14, 7), GOLD, GOLD_EDGE, 1.4],
    ["M 46 46 C 62 34, 98 34, 114 46 L 112 52 C 96 42, 64 42, 48 52 Z", XRED, XRED_EDGE, 1.2],
  ],
  eyeRim: "#bd8c66",
  brows: [["M 59 46 q 8 -5 16 -1 M 101 46 q -8 -5 -16 -1", null, "#8a5a30", 2.4]],
  mouth: [["M 70 82 Q 80 90, 90 82", null, "#7a2e2a", 2.4], ["M 80 66 q 3 6 -2 8", null, "#bd8c66", 1.6]],
  mouthOpen: [["M 68 80 Q 80 100, 92 80 Q 80 85, 68 80 Z", "#7a2e2a", "#5a1f1c", 1.4], ["M 80 66 q 3 6 -2 8", null, "#bd8c66", 1.6]],
  front: [["M 60 96 L 68 112 L 76 100 L 80 116 L 84 100 L 92 112 L 100 96 Q 80 108, 60 96 Z", XRED, XRED_EDGE, 1.4]],
  shy: [
    ["M 44 116 C 36 90, 46 62, 58 52 L 72 62 C 62 70, 58 92, 60 116 Z M 116 116 C 124 90, 114 62, 102 52 L 88 62 C 98 70, 102 92, 100 116 Z", XGREEN, XGREEN_EDGE, 1.4],
    [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, "#f6d5b3", "#bd8c66", 1.4],
  ],
};

const FIR = "#2f8a55";
const FIR_EDGE = "#1c5c36";

const xmasTree: Mascot = {
  back: [],
  body: [
    ["M 70 158 h 20 v 12 h -20 Z", "#7a5230", "#4c3016", 1.4],
    ["M 60 166 h 40 l -5 11 h -30 Z", XRED, XRED_EDGE, 1.4],
    ["M 80 88 L 122 130 L 108 128 L 134 162 C 102 156, 58 156, 26 162 L 52 128 L 38 130 Z", FIR, FIR_EDGE, 1.6],
    ["M 52 134 Q 80 152, 108 134", null, GOLD, 3],
    [`${ellipse(50, 150, 5)} ${ellipse(100, 150, 5)}`, XRED, "#fff", 1],
    [`${ellipse(78, 150, 5)}`, GOLD, "#fff", 1],
    [`${ellipse(62, 122, 4.5)} ${ellipse(98, 118, 4.5)}`, "#6fc8f0", "#fff", 1],
  ],
  armL: [["M 52 122 C 38 120, 26 126, 20 136 C 32 136, 40 138, 50 134 Z", FIR, FIR_EDGE, 1.4], [ellipse(20, 142, 6), "AGENT", "#fff", 1.4]],
  armR: [["M 108 122 C 122 120, 134 126, 140 136 C 128 136, 120 138, 110 134 Z", FIR, FIR_EDGE, 1.4], [ellipse(140, 142, 6), "AGENT", "#fff", 1.4]],
  head: [
    ["M 80 8 C 90 24, 104 36, 118 42 L 108 44 C 114 58, 122 68, 132 74 L 118 76 C 122 86, 128 94, 136 100 C 104 108, 56 108, 24 100 C 32 94, 38 86, 42 76 L 28 74 C 38 68, 46 58, 52 44 L 42 42 C 56 36, 70 24, 80 8 Z", FIR, FIR_EDGE, 1.8],
    ["M 80 -18 L 85 -3 L 101 -3 L 88 6 L 93 21 L 80 12 L 67 21 L 72 6 L 59 -3 L 75 -3 Z", GOLD, GOLD_EDGE, 1.4],
    ["M 50 92 Q 80 104, 112 88", null, GOLD, 3],
    [`${ellipse(44, 94, 5)} ${ellipse(106, 40, 4)}`, XRED, "#fff", 1],
    [`${ellipse(118, 94, 5)} ${ellipse(60, 38, 4)}`, "#6fc8f0", "#fff", 1],
    [`${ellipse(58, 74, 5.5, 3.5)} ${ellipse(102, 74, 5.5, 3.5)}`, "#f29a9a", null, 0, 0.6],
  ],
  eyeRim: FIR_EDGE,
  brows: [["M 59 45 q 8 -5 16 -1 M 101 45 q -8 -5 -16 -1", null, "#123d24", 2.4]],
  mouth: [["M 68 78 Q 80 88, 92 78", null, "#123d24", 2.6]],
  mouthOpen: [["M 68 76 Q 80 96, 92 76 Q 80 82, 68 76 Z", "#7a2e2a", "#123d24", 1.6]],
  front: [["M 58 106 Q 80 116, 102 106 L 100 113 Q 80 122, 60 113 Z", "AGENT", "#fff", 1.4]],
  shy: [
    ["M 40 124 C 36 96, 46 62, 58 52 L 72 62 C 62 70, 56 96, 60 118 Z M 120 124 C 124 96, 114 62, 102 52 L 88 62 C 98 70, 104 96, 100 118 Z", "#3fa268", FIR_EDGE, 1.6],
    [`${ellipse(66, 56, 13, 11)} ${ellipse(94, 56, 13, 11)}`, "#3fa268", FIR_EDGE, 1.6],
  ],
};

/** Odmiany postaci w stylu: agent dostaje jedną z nich po swoim kolorze. */
export const VARIANTS: Record<WorldId, readonly Mascot[]> = {
  volcano: [dino, triceratops, stegosaurus, pterodactyl],
  space: [rocket],
  dungeon: [dwarf, fatDwarf, thinDwarf, oldDwarf, whiskerDwarf, baldDwarf],
  elves: [elf, gatherer, scout, herbalist],
  cats: [gingerCat, siameseCat, tuxedoCat, persianCat, calicoCat, sphynxCat],
  dogs: [labrador, dalmatian, shepherd, dachshund, poodle, bulldog],
  christmas: [santa, reindeer, snowman, gingerbread, helper, xmasTree],
};

/** Kolory awatarów agentów (`AVATAR_HEX`): po kolejności na liście sąsiednie kolory dostają różne odmiany. */
const AGENT_COLORS = ["#1967d2", "#00796b", "#2e7d32", "#9a5b00", "#c2410c", "#c62828", "#ad1457", "#6a1b9a"];

export function variantOf(world: WorldId, color: string): number {
  const known = AGENT_COLORS.indexOf(color);
  const seed = known >= 0 ? known : [...color].reduce((sum, c) => (sum * 31 + c.charCodeAt(0)) % 9973, 0);
  return seed % VARIANTS[world].length;
}

export function mascotFor(world: WorldId, color: string, variant: number = variantOf(world, color)): Mascot {
  const list = VARIANTS[world];
  return list[variant % list.length] as Mascot;
}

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

/** Prezent z kokardą (obrys wieka w kolorze agenta). */
const present = (paper: string, ribbon: string): readonly Shape[] => [
  ["M -15 -4 h 30 v 20 h -30 Z", paper, "#00000066", 1.4],
  ["M -17 -11 h 34 v 8 h -34 Z", paper, "AGENT", 2.2],
  ["M -3.5 -11 h 7 v 27 h -7 Z", ribbon],
  ["M 0 -11 C -6 -22, -16 -18, -11 -12 Z M 0 -11 C 6 -22, 16 -18, 11 -12 Z", ribbon, "#00000055", 1],
];

/* ---------- Sanie Mikołaja (tło logowania i Zatoka), przodem w prawo, środek w (0,0), około 330 jednostek ---------- */

/** Renifer w biegu z głową w (x + 24, y - 20); `nose` to kolor nosa. */
const flyingDeer = (x: number, y: number, nose: string): readonly Shape[] => [
  [`M ${x - 18} ${y + 8} l -12 14 M ${x - 8} ${y + 10} l -4 18 M ${x + 10} ${y + 10} l 14 12 M ${x + 16} ${y + 6} l 18 8`, null, "#6b4220", 4],
  [ellipse(x, y, 24, 12), "#a8713f", "#6b4220", 1.4],
  [`M ${x + 14} ${y - 6} L ${x + 22} ${y - 24} L ${x + 34} ${y - 20} L ${x + 26} ${y + 2} Z`, "#a8713f", "#6b4220", 1.4],
  [ellipse(x + 32, y - 22, 11, 8), "#a8713f", "#6b4220", 1.4],
  [`M ${x + 28} ${y - 28} l -6 -18 l -8 -2 M ${x + 23} ${y - 40} l 6 -8 M ${x + 33} ${y - 29} l 2 -14 l 8 -4`, null, "#d8b47a", 3],
  [ellipse(x + 43, y - 21, 3.6), nose],
  [ellipse(x + 34, y - 25, 1.8), "#10131c"],
  [`M ${x + 20} ${y - 18} l 10 12`, null, "#c8323c", 3.5],
];

export const SLEIGH: readonly Shape[] = [
  // lejce i płozy
  ["M -70 -6 Q 0 14, 62 -4 L 132 -14", null, "#f0c04a", 1.8],
  ["M -158 34 H -62 C -48 34, -44 22, -54 18 M -140 20 v 14 M -86 20 v 14", null, "#f0c04a", 4.5],
  // worek z prezentami i Mikołaj
  [ellipse(-140, -14, 20, 22), "#8a5a34", "#57361c", 1.6],
  ["M -150 -40 h 16 v 14 h -16 Z", "#2f7d4f", "#f4f1e8", 2],
  [ellipse(-104, -10, 17, 20), "#c8323c", "#86202a", 1.6],
  [ellipse(-101, -35, 13), "#f2c4a0", "#b47c55", 1.2],
  ["M -115 -31 C -116 -8, -88 -6, -86 -31 C -90 -24, -96 -24, -101 -27 C -106 -24, -111 -25, -115 -31 Z", "#fff", "#a9b6cc", 1.2],
  [`${ellipse(-101, -39, 3)} ${ellipse(-93, -39, 3)}`, "#fff", "#b47c55", 0.8],
  [`${ellipse(-100.2, -38.8, 1.9)} ${ellipse(-92.2, -38.8, 1.9)}`, "#10131c"],
  ["M -104 -28 Q -96 -19, -89 -28 Z", "#7a2e2a", "#5a1f1c", 1],
  ["M -95 -31 C -99 -26, -106 -26, -110 -30 C -104 -30, -101 -34, -95 -33 C -90 -34, -87 -30, -82 -30 C -86 -26, -92 -26, -95 -31 Z", "#fff", "#a9b6cc", 0.9],
  [ellipse(-94, -33, 3.6, 3), "#e8927a", "#b47c55", 0.8],
  ["M -115 -45 C -113 -64, -96 -67, -80 -58 L -90 -54 L -89 -45 Z", "#c8323c", "#86202a", 1.4],
  [ellipse(-79, -57, 4.5), "#fff", "#a9b6cc", 0.8],
  ["M -117 -47 h 31 v 5 h -31 Z", "#fff", "#a9b6cc", 0.8],
  ["M -92 -14 L -72 -8", null, "#c8323c", 8],
  // kadłub sań
  ["M -168 -22 C -158 -18, -156 -4, -136 -4 L -82 -4 C -70 -4, -68 -18, -58 -26 C -46 -30, -46 -12, -58 -8 C -60 10, -70 22, -88 22 L -140 22 C -160 22, -170 6, -168 -22 Z", "#b52a36", "#f0c04a", 2.4],
  ...flyingDeer(-12, 2, "#3a2a20"),
  ...flyingDeer(54, -8, "#3a2a20"),
  ...flyingDeer(120, -18, "#ff3b3b"),
];

export const TASKS: Record<WorldId, readonly (readonly Shape[])[]> = {
  volcano: [METEOR],
  space: [ASTEROID, UFO],
  dungeon: [FIEND],
  elves: [MUSHROOM, BERRIES, APPLE],
  cats: [mouse("#9aa0a8", "#5b616b"), mouse("#a8784e", "#6a4528"), mouse("#f1efe9", "#a59f92")],
  dogs: [BONE, HAM_BONE, BISCUIT],
  christmas: [present("#c8323c", "#ffd45c"), present("#2f7d4f", "#f4f1e8"), present("#3567b8", "#ff8a8a")],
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
  // kłębek włóczki z ogonkiem nitki
  cats: [
    ["M -8 3 C -16 6, -18 -2, -25 2", null, "#d9538a", 1.8],
    [ellipse(0, 0, 9), "#e8699c", "#a83a68", 1.4],
    ["M -7 -4 Q 0 2, 8 -2 M -6 5 Q 1 -2, 5 -7 M -2 8 Q 4 4, 8 3", null, "#a83a68", 1.2],
  ],
  // śnieżka
  christmas: [
    [ellipse(-9, 2, 5), "#fff", null, 0, 0.45],
    [ellipse(0, 0, 9), "#f4f8ff", "#9db4d6", 1.4],
    [`${ellipse(-3, -3, 2.4)} ${ellipse(3, 3, 1.6)}`, "#cfdcf2"],
  ],
  // piłka tenisowa
  dogs: [
    [ellipse(0, 0, 9), "#d6e84a", "#8c9a1e", 1.4],
    ["M -6 -6.5 C 1 -3, 1 3, -6 6.5 M 6 -6.5 C -1 -3, -1 3, 6 6.5", null, "#fff", 1.6],
  ],
};
