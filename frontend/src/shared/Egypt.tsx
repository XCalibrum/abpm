// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "./cn";
import { Camel } from "./Camel";

/** Gwiazdy i ziarenka piasku: stałe pozycje (bez losowania przy każdym rysowaniu). */
const STARS = Array.from({ length: 46 }, (_, i) => ({ x: (i * 197.3) % 1200, y: (i * i * 37.7 + i * 11) % 340, r: 0.8 + (i % 3) * 0.6 }));
const SAND = Array.from({ length: 24 }, (_, i) => ({ top: 58 + ((i * 17.3) % 40), size: 2 + (i % 3), dur: 7 + (i % 6) * 1.6, delay: -(i * 0.9) }));

/** Małe wielbłądy na piasku: pozycja i szerokość w procentach sceny, kolor kołnierza. */
const FLOCK = [
  { left: 5, bottom: 4, width: 6, color: "#b5473a", delay: 0 },
  { left: 12, bottom: 2, width: 4.5, color: "#3f8a6c", delay: -1.2 },
  { left: 78, bottom: 3, width: 7, color: "#2f6f9f", delay: -0.6 },
  { left: 88, bottom: 7, width: 4, color: "#c9822f", delay: -1.8 },
] as const;

/** Krokodyl w Nilu: płynie w lewo i co jakiś czas otwiera paszczę. Oś wody w y = 0. */
function Crocodile({ x, y }: { x: number; y: number }) {
  return (
    <g transform={`translate(${x} ${y})`} data-testid="egypt-crocodile">
      <g className="egy-croc">
        <path className="egy-croc-skin" d="M -52 -6 C -30 -26, 30 -26, 56 -12 C 74 -6, 92 -10, 108 -26 C 104 0, 84 12, 56 10 L -40 10 Z" />
        <path className="egy-croc-skin" d="M -28 -20 l 8 -10 l 7 9 l 8 -11 l 8 11 l 8 -10 l 8 11 l 8 -8 l 7 10 Z" />
        <path className="egy-croc-skin" d="M -44 -2 L -116 2 C -124 3, -122 11, -112 11 L -44 10 Z" />
        <g className="egy-croc-jaw">
          <path className="egy-croc-skin" d="M -40 -12 L -112 -8 C -124 -8, -124 1, -112 1 L -44 3 Z" />
          <path fill="#fff" d="M -108 1 l 4 6 l 4 -6 Z M -94 1 l 4 6 l 4 -6 Z M -80 2 l 4 6 l 4 -6 Z M -66 2 l 4 6 l 4 -6 Z" />
          <circle cx={-112} cy={-8} r={4} className="egy-croc-skin" />
        </g>
        <circle className="egy-croc-skin" cx={-40} cy={-18} r={11} />
        <circle cx={-42} cy={-20} r={5.5} fill="#f4e36a" />
        <ellipse cx={-43} cy={-20} rx={1.6} ry={4} fill="#1d2a12" />
        <path className="egy-wave" style={{ animation: "none" }} d="M -130 12 q 24 -8 48 0 t 48 0 t 48 0 t 48 0 t 48 0" />
      </g>
    </g>
  );
}

/** Wielbłąd idący w lewo, stopy w (0, 0). */
function Walker({ x, y, size, delay }: { x: number; y: number; size: number; delay: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <g className="egy-step" style={{ animationDelay: `${delay}s` }}>
        <path className="egy-camel-leg" d="M -26 -34 L -30 -16 L -28 0 M -14 -32 L -12 -16 L -16 0 M 16 -34 L 12 -16 L 16 0 M 28 -36 L 32 -16 L 30 0" />
        <path className="egy-camel" d="M -34 -38 C -34 -48, -22 -48, -18 -52 C -12 -70, 0 -70, 6 -54 C 10 -58, 14 -68, 20 -68 C 28 -68, 28 -52, 34 -46 C 40 -40, 36 -30, 28 -30 L -24 -28 C -30 -28, -34 -32, -34 -38 Z" />
        <path className="egy-camel" d="M -26 -40 C -40 -38, -44 -52, -46 -66 C -48 -72, -62 -68, -64 -74 C -64 -80, -54 -82, -48 -80 L -46 -85 L -43 -79 C -36 -76, -36 -62, -34 -54 C -32 -48, -26 -48, -22 -48 Z" />
        <path className="egy-camel-leg" d="M 35 -42 q 6 6 3 16" />
        <path className="egy-saddle" d="M -16 -52 C -10 -62, 0 -62, 4 -52 L 6 -40 L -18 -38 Z" />
        <circle cx={-53} cy={-76} r={1.6} fill="#2b1c0e" />
      </g>
    </g>
  );
}

/** Flaming stojący na jednej nodze w wodzie, stopa w (0, 0). */
function Flamingo({ x, y, size, delay, flip = false }: { x: number; y: number; size: number; delay: number; flip?: boolean }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -size : size} ${size})`}>
      <path className="egy-flamingo-leg" d="M 0 0 L 0 -34 M 4 -32 L 16 -22 L 2 -16" />
      <g className="egy-bob" style={{ animationDelay: `${delay}s` }}>
        <path className="egy-flamingo" d="M -16 -40 C -10 -54, 14 -52, 18 -42 L 28 -36 L 14 -36 C 6 -28, -10 -30, -16 -40 Z" />
        <path className="egy-flamingo-neck" d="M -10 -42 C -26 -48, -10 -60, -18 -70" />
        <circle className="egy-flamingo" cx={-19} cy={-71} r={5} />
        <path d="M -23 -72 C -30 -72, -31 -66, -29 -62 C -28 -67, -25 -68, -21 -67 Z" fill="#2b1c0e" />
      </g>
    </g>
  );
}

/** Struś (samica): brązowe pióra, jasny ogon, długa szyja. Stopy w (0, 0). */
function Ostrich({ x, y, size }: { x: number; y: number; size: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <path className="egy-ostrich-leg" d="M -6 -34 L -14 -18 L -8 0 M 8 -34 L 14 -16 L 8 0" />
      <path fill="#a87b55" d="M -24 -48 C -18 -68, 22 -70, 28 -52 C 30 -36, -18 -28, -24 -48 Z" />
      <path fill="#f4efe2" d="M 24 -58 C 40 -66, 42 -48, 30 -42 C 32 -50, 28 -56, 24 -58 Z" />
      <g className="egy-peck">
        <path className="egy-ostrich-leg" d="M -20 -52 C -34 -58, -28 -76, -32 -90" />
        <circle className="egy-ostrich-head" cx={-32} cy={-93} r={6} />
        <path fill="#c98a4a" d="M -37 -94 L -48 -91 L -37 -89 Z" />
        <circle cx={-34} cy={-95} r={1.6} fill="#2b1c0e" />
      </g>
    </g>
  );
}

/** Biała czapla w locie, do klucza nad piramidami. */
function Flyer({ y, size, dur, delay }: { y: number; size: number; dur: number; delay: number }) {
  return (
    <g className="egy-fly" style={{ animationDuration: `${dur}s`, animationDelay: `${delay}s` }}>
      <g transform={`translate(0 ${y}) scale(${size})`}>
        <path className="egy-bird egy-wing" d="M -22 -10 C -12 -10, -4 -4, 0 0 C 4 -4, 12 -10, 22 -10 C 14 -4, 8 2, 2 5 L 14 6 L 1 8 L -4 4 C -10 0, -14 -6, -22 -10 Z" />
      </g>
    </g>
  );
}

/**
 * Egipt w tle (styl `egypt`): niebo (noc z gwiazdami w motywie ciemnym), piramidy, Sfinks, karawana wielbłądów,
 * Nil z flamingami i krokodylem, palmy, struś, ptaki w locie i piasek niesiony wiatrem. Tylko ozdoba: nie łapie kliknięć i stoi
 * przy ograniczonym ruchu. `flock` = false chowa małe wielbłądy (gdy na ekranie jest już własny).
 */
export function EgyptScene({ flock = true, className }: { flock?: boolean; className?: string }) {
  return (
    <div aria-hidden data-testid="egypt" className={cn("egy-scene pointer-events-none overflow-hidden", className)}>
      <svg viewBox="0 0 1200 800" preserveAspectRatio="xMidYMax slice" className="absolute inset-0 h-full w-full">
        <defs>
          <linearGradient id="egy-sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" className="egy-sky-top" />
            <stop offset="1" className="egy-sky-bottom" />
          </linearGradient>
        </defs>
        <rect width="1200" height="800" fill="url(#egy-sky)" />
        <g className="egy-night" fill="#fff">
          {STARS.map((s, i) => (
            <circle key={i} cx={s.x} cy={s.y} r={s.r} opacity={0.7} />
          ))}
        </g>
        <circle className="egy-sun" cx={960} cy={150} r={52} />
        <Flyer y={190} size={1} dur={38} delay={-6} />
        <Flyer y={225} size={0.8} dur={38} delay={-4} />
        <Flyer y={160} size={0.7} dur={38} delay={-3} />
        <Flyer y={300} size={0.6} dur={52} delay={-27} />
        {/* piramidy: jasna i zacieniona ściana */}
        <g>
          <path className="egy-pyr-light" d="M 40 560 L 260 340 L 480 560 Z" />
          <path className="egy-pyr-shade" d="M 260 340 L 480 560 L 320 560 Z" />
          <path className="egy-pyr-light" d="M 300 560 L 470 400 L 640 560 Z" />
          <path className="egy-pyr-shade" d="M 470 400 L 640 560 L 510 560 Z" />
          <path className="egy-pyr-light" d="M 540 560 L 630 478 L 720 560 Z" />
          <path className="egy-pyr-shade" d="M 630 478 L 720 560 L 652 560 Z" />
        </g>
        <path className="egy-dune-far" d="M -20 562 C 160 520, 340 576, 560 550 S 940 524, 1220 560 L 1220 800 L -20 800 Z" />
        {/* Sfinks */}
        <g transform="translate(850 582)">
          <path className="egy-sphinx" d="M -130 0 L -130 -16 L -56 -20 C -50 -40, -40 -48, -30 -50 L -30 -62 L -48 -66 L -38 -108 C -34 -132, 26 -132, 30 -108 L 40 -66 L 22 -62 L 22 -50 C 70 -56, 130 -52, 148 -26 C 156 -12, 150 0, 140 0 Z" />
          <path className="egy-sphinx-shade" d="M -38 -108 C -34 -132, 26 -132, 30 -108 L 40 -66 L 22 -62 L 18 -96 C 6 -106, -16 -106, -26 -96 L -30 -62 L -48 -66 Z" />
          <path className="egy-sphinx-line" d="M -40 -98 L -22 -96 M -44 -84 L -28 -82 M 16 -96 L 34 -98 M 20 -82 L 36 -84 M -130 -8 L -70 -9 M 70 -8 C 82 -36, 118 -38, 128 -14 M -18 -84 q 6 -4 12 0 M 0 -84 q 6 -4 12 0 M -7 -68 q 5 3 10 0" />
        </g>
        {/* Nil i flamingi */}
        <path className="egy-water" d="M -20 640 C 180 622, 420 656, 640 638 S 1000 620, 1220 642 L 1220 700 C 1000 684, 820 712, 600 698 S 200 684, -20 702 Z" />
        <path className="egy-wave" d="M -100 668 q 50 -10 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0" />
        <Flamingo x={170} y={682} size={1} delay={0} />
        <Flamingo x={232} y={668} size={0.82} delay={-1.4} flip />
        <Flamingo x={1090} y={676} size={0.9} delay={-0.7} />
        <Crocodile x={720} y={676} />
        <path className="egy-sand" d="M -20 704 C 200 676, 420 712, 640 698 S 1040 670, 1220 700 L 1220 800 L -20 800 Z" />
        {/* karawana */}
        <g className="egy-caravan">
          <Walker x={430} y={610} size={0.75} delay={0} />
          <Walker x={505} y={612} size={0.68} delay={-0.5} />
          <Walker x={570} y={610} size={0.6} delay={-0.9} />
        </g>
        {/* palmy */}
        {[
          { x: 70, y: 730, s: 1.15, d: 0 },
          { x: 1150, y: 722, s: 0.95, d: -2 },
        ].map((p) => (
          <g key={p.x} transform={`translate(${p.x} ${p.y}) scale(${p.s})`}>
            <path className="egy-trunk" d="M -8 0 C -4 -70, 4 -120, 22 -170 L 34 -166 C 20 -116, 14 -68, 12 0 Z" />
            <g className="egy-palm" style={{ animationDelay: `${p.d}s` }}>
              <path className="egy-leaf" d="M 28 -170 C 0 -206, -44 -196, -66 -164 C -30 -182, -4 -178, 28 -170 Z M 28 -170 C 24 -212, 60 -230, 94 -214 C 60 -208, 40 -192, 28 -170 Z M 28 -170 C 60 -198, 102 -184, 114 -150 C 84 -172, 58 -176, 28 -170 Z M 28 -170 C -2 -176, -30 -150, -36 -122 C -14 -148, 6 -160, 28 -170 Z M 28 -170 C 56 -172, 76 -148, 76 -118 C 62 -146, 48 -160, 28 -170 Z" />
              <path fill="#8a4f22" d="M 22 -166 a 6 6 0 1 0 12 0 a 6 6 0 1 0 -12 0 Z M 32 -160 a 6 6 0 1 0 12 0 a 6 6 0 1 0 -12 0 Z" />
            </g>
          </g>
        ))}
        <Ostrich x={300} y={756} size={1} />
      </svg>
      {flock &&
        FLOCK.map((p) => (
          <div key={p.left} className="egy-hop absolute" style={{ left: `${p.left}%`, bottom: `${p.bottom}%`, width: `${p.width}%`, maxWidth: 90, minWidth: 34, animationDelay: `${p.delay}s` }}>
            <Camel color={p.color} still viewBox="0 0 160 178" className="h-auto w-full" />
          </div>
        ))}
      {SAND.map((s, i) => (
        <span key={i} className="egy-grain" style={{ top: `${s.top}%`, width: s.size * 2, height: s.size / 2 + 1, animationDuration: `${s.dur}s`, animationDelay: `${s.delay}s` }} />
      ))}
    </div>
  );
}
