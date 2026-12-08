// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Statki zatapiane błędnym hasłem: sylwetka żaglowca pojawia się nad ekranem, przechyla się
 * i powoli tonie za dnem (animacja `login-sink` w index.css). Każde błędne hasło topi statek.
 * Pozycja jest deterministyczna: generator pseudolosowy (ten sam trik LCG co w LoginFish.tsx)
 * z ziarnem równym numerowi próby, więc scenka jest stabilna przy ponownych renderach.
 * Tylko dekoracja (aria-hidden).
 */

export interface SunkShip {
  key: number;
  /** pozycja w poziomie na ekranie (% szerokości) */
  x: number;
  /** szerokość statku (px) */
  width: number;
  /** czas tonięcia (s) */
  dur: number;
  /** końcowe przechylenie (deg) */
  tilt: number;
  /** dryf w poziomie (px) */
  drift: number;
}

/** Deterministyczny generator pseudolosowy (ten sam wzór co w LoginFish.tsx): to samo ziarno, ta sama sekwencja. */
const makeRng = (seed: number) => {
  let s = seed;
  return () => ((s = (s * 9301 + 49297) % 233280) / 233280);
};

/** Rozmieszczenie statku dla próby numer `seed` (1, 2, …): pozycja, szerokość, tempo, przechył i dryf są inne. */
export function makeSunkShip(seed: number): SunkShip {
  const rnd = makeRng(seed * 7919 + 104729);
  return {
    key: seed,
    x: Math.round(8 + rnd() * 84),
    width: Math.round(84 + rnd() * 80),
    dur: Math.round((4.6 + rnd() * 2.4) * 10) / 10,
    tilt: Math.round(38 + rnd() * 40),
    drift: Math.round(-70 + rnd() * 140),
  };
}

/** Statek tonący z boku: kadłub, maszt z banderą, pełnia żagla z podartą krawędzią i gol. */
function ShipSvg() {
  return (
    <svg aria-hidden viewBox="0 0 150 170">
      <path d="M 6 106 L 144 106 C 138 132, 112 150, 75 150 C 38 150, 12 132, 6 106 Z" />
      <path d="M 73 106 L 73 8 L 77 8 L 77 106 Z" />
      <path className="login-sinking-sail" d="M 78 14 C 103 32, 113 64, 115 102 L 105 95 L 97 102 L 89 95 L 78 102 Z" />
      <path className="login-sinking-sail" d="M 70 26 C 54 44, 46 72, 44 102 L 70 102 Z" />
      <path className="login-sinking-sail" d="M 77 8 L 101 15 L 77 23 Z" />
    </svg>
  );
}

/** Flota tonących statków: jeden na każde błędne hasło, każdy tonie w swoim tempie i pod swoim kątem. */
export function SinkingShips({ ships }: { ships: SunkShip[] }) {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0">
      {ships.map((s) => (
        <span
          key={s.key}
          className="login-sinking"
          style={{ left: `${s.x}%`, width: s.width, ["--dur" as string]: `${s.dur}s`, ["--tilt" as string]: `${s.tilt}deg`, ["--dx" as string]: `${s.drift}px` }}
        >
          <ShipSvg />
        </span>
      ))}
    </div>
  );
}