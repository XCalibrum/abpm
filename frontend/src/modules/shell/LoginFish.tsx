/**
 * Morscy mieszkańcy ekranu logowania: ławka małych rybek, dwa rekiny i dwa wieloryby.
 * Każde zwierzę to sylwetka płynąca przez cały viewport (animacje CSS w index.css: login-swim, login-bob),
 * rysowana pod formularzem logowania. Pozycje, głębokości i prędkości powstają raz, przy ładowaniu modułu,
 * deterministycznym generatorem pseudolosowym (ta sama sztuczka co przy BUBBLES w LoginPage.tsx),
 * więc scena jest stabilna między renderami. Tylko ozdoba (aria-hidden).
 */

type Species = "small" | "shark" | "whale";

/** Kształty SVG zwierząt: viewBox, ścieżki sylwetki, oko (x, y, r) i opcjonalne kreski (fontanna wieloryba). */
const SHAPES: Record<Species, { viewBox: string; paths: string[]; eye: [number, number, number]; lines?: string[] }> = {
  // Mała rybka: ciało-soczewica, wklęsły ogon, płetwa grzbietowa i brzuszna — wszystkie zwrócone w prawo.
  small: {
    viewBox: "0 0 100 56",
    paths: ["M 97 28 C 80 10, 42 8, 20 28 C 42 48, 80 46, 97 28 Z", "M 22 28 L 2 13 L 8 28 L 2 43 Z", "M 46 14 L 56 2 L 66 15 Z", "M 60 40 L 54 52 L 72 44 Z"],
    eye: [82, 24, 3],
  },
  // Rekiny: ostry ryj, trójkątna płetwa grzbietowa, księżycowy ogon i płetwa piersiowa.
  shark: {
    viewBox: "0 0 200 90",
    paths: [
      "M 198 40 C 172 24, 132 16, 92 20 C 58 23, 28 31, 10 42 C 30 53, 66 59, 104 57 C 146 55, 178 49, 198 40 Z",
      "M 84 21 C 88 8, 96 1, 106 3 C 108 12, 110 18, 110 23 Z",
      "M 12 40 C 4 30, 0 18, 2 4 C 8 16, 15 26, 24 34 Z",
      "M 12 44 C 6 52, 4 62, 6 74 C 12 64, 19 56, 26 49 Z",
      "M 116 54 C 114 64, 108 72, 98 78 C 102 66, 104 58, 104 53 Z",
    ],
    eye: [176, 33, 3.5],
  },
  // Wieloryb: tępy ryj po lewej, ciało zwężające się do statecznika ogonowego po prawej, fontanna ponad głową.
  whale: {
    viewBox: "0 -26 300 150",
    paths: [
      "M 46 14 C 24 22, 10 38, 10 56 C 10 76, 26 90, 54 94 C 130 102, 214 92, 266 58 C 214 30, 130 10, 46 14 Z",
      "M 262 58 C 276 46, 288 32, 296 12 C 294 34, 290 48, 282 58 C 290 68, 294 82, 296 100 C 288 84, 276 70, 262 62 Z",
    ],
    eye: [40, 46, 4.5],
    lines: ["M 88 12 C 82 0, 84 -8, 92 -16", "M 98 12 C 104 2, 110 -4, 118 -10"],
  },
};

/** Deterministyczny generator pseudolosowy (to samo wzory co w BUBBLES): ta sama sekwencja dla danego ziarna. */
const makeRng = (seed: number) => {
  let s = seed;
  return () => ((s = (s * 9301 + 49297) % 233280) / 233280);
};

const rnd = makeRng(20261207);
const pick = (lo: number, hi: number) => lo + rnd() * (hi - lo);
const tenth = (n: number) => Math.round(n * 10) / 10;

/** Pojedynczy mieszkaniec: gatunek, szerokość (px), głębokość (top, %), czas przepłynęcia (s), ujemne opóźnienie fazy, kierunek (flip = zwrócony w lewo). */
interface Creature {
  species: Species;
  width: number;
  top: number;
  dur: number;
  delay: number;
  flip: boolean;
  bob: number;
}

/** Stawka: wieloryby (największe, najgłębiej i najwolniej), potem rekiny, na wierzch ławka małych rybek. */
const CREATURES: Creature[] = [
  ...[0, 1].map((i) => ({
    species: "whale" as const,
    width: 280 + i * 110,
    top: 38 + i * 20,
    dur: 110 + i * 50,
    delay: -tenth(pick(0, 60)),
    flip: i === 0,
    bob: tenth(pick(7, 10)),
  })),
  ...[0, 1].map((i) => ({
    species: "shark" as const,
    width: 150 + i * 45,
    top: 30 + i * 24,
    dur: 48 + i * 16,
    delay: -tenth(pick(0, 40)),
    flip: i === 1,
    bob: tenth(pick(5, 8)),
  })),
  ...Array.from({ length: 14 }, () => ({
    species: "small" as const,
    width: Math.round(pick(22, 56)),
    top: Math.round(pick(4, 82)),
    dur: Math.round(pick(13, 30)),
    delay: -tenth(pick(0, 30)),
    flip: rnd() < 0.5,
    bob: tenth(pick(3.5, 6.5)),
  })),
];

function CreatureSvg({ species }: { species: Species }) {
  const s = SHAPES[species];
  const [, , vw, vh] = s.viewBox.split(" ");
  return (
    <svg aria-hidden viewBox={s.viewBox} style={{ aspectRatio: `${vw} / ${vh}` }}>
      {s.paths.map((d, i) => (
        <path key={i} d={d} />
      ))}
      {s.eye && <circle className="login-fish-eye" cx={s.eye[0]} cy={s.eye[1]} r={s.eye[2]} />}
      {s.lines?.map((d, i) => (
        <path key={i} className="login-fish-line" d={d} />
      ))}
    </svg>
  );
}

/** Cała scena: 18 zwierząt płynących przez viewport w różnych głębokościach i tempach. */
export function FishSchool() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      {CREATURES.map((c, i) => (
        <span
          key={i}
          data-species={c.species}
          className={c.flip ? "login-creature login-creature-rtl" : "login-creature"}
          style={{ top: `${c.top}%`, width: c.width, ["--dur" as string]: `${c.dur}s`, ["--delay" as string]: `${c.delay}s`, ["--bob" as string]: `${c.bob}s` }}
        >
          <span className={c.flip ? "login-creature-flip" : undefined}>
            <CreatureSvg species={c.species} />
          </span>
        </span>
      ))}
    </div>
  );
}