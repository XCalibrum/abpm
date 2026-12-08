// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Morscy mieszkańcy ekranu logowania: ławka małych rybek, dwa rekiny i dwa wieloryby.
 * Każde zwierzę to sylwetka płynąca przez cały viewport (animacje CSS w index.css: login-swim, login-bob),
 * rysowana pod formularzem logowania. Pozycje, głębokości i prędkości powstają raz, przy ładowaniu modułu,
 * deterministycznym generatorem pseudolosowym (ta sama sztuczka co przy BUBBLES w LoginPage.tsx),
 * więc scena jest stabilna między renderami. Tylko ozdoba (aria-hidden).
 *
 * Kliknięcie w zwierzę je straszy: obroci się na przeciwną stronę (login-turn) i ucieka w nowym kierunku —
 * klasa login-creature-flee podstawia szybką animację login-flee (z aktualnej pozycji na próg ekranu),
 * a ogon trzepocze w panice (login-tail-wag).
 */

import { useState, type MouseEvent as ReactMouseEvent } from "react";

type Species = "small" | "shark" | "whale";

/** Kształty SVG zwierząt: viewBox, ścieżki sylwetki, oko (x, y, r), opcjonalne kreski (fontanna wieloryba) i numery ścieżek ogona (do miotania przy ucieczce). */
const SHAPES: Record<Species, { viewBox: string; paths: string[]; eye: [number, number, number]; lines?: string[]; tails: number[] }> = {
  // Mała rybka: ciało-soczewica, wklęsły ogon, płetwa grzbietowa i brzuszna — wszystkie zwrócone w prawo.
  small: {
    viewBox: "0 0 100 56",
    paths: ["M 97 28 C 80 10, 42 8, 20 28 C 42 48, 80 46, 97 28 Z", "M 22 28 L 2 13 L 8 28 L 2 43 Z", "M 46 14 L 56 2 L 66 15 Z", "M 60 40 L 54 52 L 72 44 Z"],
    eye: [82, 24, 3],
    tails: [1],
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
    tails: [2, 3],
  },
  // Wieloryb: zwrócony w prawo jak mała rybka i rekin (ścieżki lustrzane: x' = 300 - x) — w przeciwną stronę niż
  // początkowo, bo przy jednojnej logice flip/rtl kształt zwrócony w lewo płynął stale tyłem. Tępy ryj po prawej,
  // statecznik ogonowy po lewej, fontanna ponad głową.
  whale: {
    viewBox: "0 -26 300 150",
    paths: [
      "M 254 14 C 276 22, 290 38, 290 56 C 290 76, 274 90, 246 94 C 170 102, 86 92, 34 58 C 86 30, 170 10, 254 14 Z",
      "M 38 58 C 24 46, 12 32, 4 12 C 6 34, 10 48, 18 58 C 10 68, 6 82, 4 100 C 12 84, 24 70, 38 62 Z",
    ],
    eye: [260, 46, 4.5],
    lines: ["M 212 12 C 218 0, 216 -8, 208 -16", "M 202 12 C 196 2, 190 -4, 182 -10"],
    tails: [1],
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
        <path key={i} className={s.tails.includes(i) ? "login-fish-tail" : undefined} d={d} />
      ))}
      {s.eye && <circle className="login-fish-eye" cx={s.eye[0]} cy={s.eye[1]} r={s.eye[2]} />}
      {s.lines?.map((d, i) => (
        <path key={i} className="login-fish-line" d={d} />
      ))}
    </svg>
  );
}

/** Czas ucieczki (s) zależny od gatunku: małe rybki uciekają najszybciej, wieloryby leniwie odpływają najdłużej. */
const FLEE_DUR: Record<Species, [number, number]> = { small: [0.9, 1.4], shark: [1.2, 1.8], whale: [1.6, 2.2] };

/** Parametry jednej ucieczki: bieżące translateX (px), cel za progiem ekranu (px) i czas trwania (s). */
interface Flee {
  from: number;
  to: number;
  dur: number;
}

/** Cała scena: 18 zwierząt płynących przez viewport w różnych głębokościach i tempach; kliknięcie straszy je ucieczką. */
export function FishSchool() {
  const [flees, setFlees] = useState<Record<number, Flee>>({});
  // Po ucieczce: po ilu sekundach zwierzę wpłynie z powrotem zza krawędzi.
  const [returns, setReturns] = useState<Record<number, number>>({});

  /** Klik w zwierzę: obroci się i ucieka w przeciwną stronę niż dotąd; ucieczka startuje z bieżącej pozycji (bez skoku). */
  const startFlee = (i: number, c: Creature) => (e: ReactMouseEvent<HTMLSpanElement>) => {
    if (flees[i]) return;
    const from = e.currentTarget.getBoundingClientRect().left;
    // Po obrocie ryba płynie w drugą stronę: te, co dotąd płynęły w lewo (flip), uciekają w prawo, i odwrotnie.
    const to = c.flip ? window.innerWidth + 40 : -(c.width * 1.2 + 60);
    const [lo, hi] = FLEE_DUR[c.species];
    const dur = lo + Math.random() * (hi - lo);
    setFlees((prev) => ({ ...prev, [i]: { from, to, dur } }));
  };

  /** Koniec animacji ucieczki: po chwili poza ekranem zwierzę zaczyna trasę od początku, więc wpływa zza krawędzi. */
  const endFlee = (i: number) => {
    setReturns((prev) => ({ ...prev, [i]: tenth(1.5 + Math.random() * 3) }));
    setFlees((prev) => {
      if (!(i in prev)) return prev;
      const next = { ...prev };
      delete next[i];
      return next;
    });
  };

  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      {CREATURES.map((c, i) => {
        const flee = flees[i];
        const fleeing = Boolean(flee);
        // Klik obraca zwierzę: w trakcie ucieczki jest zwrócone przeciwnie niż normalnie.
        const facing = fleeing ? !c.flip : c.flip;
        return (
          // Scena jest wyłącznie ozdobna (aria-hidden, pointer-events-none w kontenerze), więc nie udostępniam
          // interakcji z klawiatury — klik służy tylko za zabawę dla myszy.
          // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
          <span
            key={i}
            data-species={c.species}
            className={[c.flip ? "login-creature login-creature-rtl" : "login-creature", flee ? "login-creature-flee" : ""].join(" ")}
            style={{
              top: `${c.top}%`,
              width: c.width,
              ["--dur" as string]: `${c.dur}s`,
              ["--delay" as string]: `${returns[i] ?? c.delay}s`,
              ["--emerge" as string]: `${tenth((i * 0.7) % 2.5)}s`,
              ["--bob" as string]: `${c.bob}s`,
              ...(flee
                ? {
                    ["--flee-from" as string]: `${flee.from}px`,
                    ["--flee-to" as string]: `${flee.to}px`,
                    ["--flee-dur" as string]: `${flee.dur}s`,
                  }
                : {}),
            }}
            onClick={startFlee(i, c)}
            onAnimationEnd={(e) => {
              if (e.target === e.currentTarget) endFlee(i);
            }}
          >
            <span
              className={[facing ? "login-creature-flip" : "", fleeing ? "login-creature-turn" : ""].filter(Boolean).join(" ") || undefined}
              style={
                flee
                  ? {
                      ["--flip-from" as string]: c.flip ? "-1" : "1",
                      ["--flip-to" as string]: c.flip ? "1" : "-1",
                    }
                  : undefined
              }
            >
              <CreatureSvg species={c.species} />
            </span>
          </span>
        );
      })}
    </div>
  );
}