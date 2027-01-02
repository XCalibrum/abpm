// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "./cn";
import { photoUrl, usePhoto } from "./look";
import { useTheme } from "./theme";
import { Penguin } from "./Penguin";

/** Płatki śniegu: stałe pozycje (bez losowania przy każdym rysowaniu). */
const SNOW = Array.from({ length: 36 }, (_, i) => ({ left: (i * 61.8) % 100, size: 2 + (i % 4), dur: 9 + (i % 7) * 1.7, delay: -(i * 1.3) }));
const STARS = Array.from({ length: 40 }, (_, i) => ({ x: (i * 197.3) % 1200, y: (i * 83.7) % 300, r: 0.8 + (i % 3) * 0.6 }));

/** Małe pingwiny na krach: pozycja i szerokość w procentach sceny, kolor szalika. */
const FLOCK = [
  { left: 6, bottom: 25, width: 7, color: "#e53935", delay: 0 },
  { left: 13, bottom: 23, width: 5, color: "#43a047", delay: -1.2 },
  { left: 72, bottom: 26, width: 6, color: "#1e88e5", delay: -0.6 },
  { left: 80, bottom: 23, width: 8, color: "#fb8c00", delay: -1.8 },
  { left: 90, bottom: 27, width: 4, color: "#8e24aa", delay: -2.4 },
] as const;

/** Ryba w wodzie (w układzie sceny). */
function Fish({ y, size, dur, delay, back = false }: { y: number; size: number; dur: number; delay: number; back?: boolean }) {
  return (
    <g className={back ? "peng-swim-back" : "peng-swim"} style={{ animationDuration: `${dur}s`, animationDelay: `${delay}s` }}>
      <g transform={`translate(0 ${y}) scale(${back ? -size : size} ${size})`} className="peng-fish">
        <path d="M -16 0 C -8 -9, 8 -9, 18 0 C 8 9, -8 9, -16 0 Z M -13 0 L -27 -9 L -27 9 Z" />
        <circle cx={10} cy={-2} r={1.8} className="peng-fish-eye" />
      </g>
    </g>
  );
}

/**
 * Antarktyda w tle (styl `penguins`): niebo z zorzą (noc w motywie ciemnym), góry lodowe, morze z rybami i wielorybem,
 * kry z foką i pingwinami, padający śnieg. Tylko ozdoba: nie łapie kliknięć i stoi przy ograniczonym ruchu.
 * `flock` = false chowa pingwiny na krach (gdy na ekranie jest już własny).
 */
export function AntarcticScene({ flock = true, className }: { flock?: boolean; className?: string }) {
  const photo = usePhoto();
  const { resolved } = useTheme();
  if (photo) {
    return (
      <div aria-hidden data-testid="antarctic" className={cn("peng-scene pointer-events-none overflow-hidden", className)}>
        <img src={photoUrl(resolved === "dark" ? "night" : "day", "penguins")} alt="" className="absolute inset-0 h-full w-full object-cover object-[75%_100%]" />
        {SNOW.map((s, i) => (
          <span key={i} className="peng-snow" style={{ left: `${s.left}%`, width: s.size, height: s.size, animationDuration: `${s.dur}s`, animationDelay: `${s.delay}s` }} />
        ))}
      </div>
    );
  }
  return (
    <div aria-hidden data-testid="antarctic" className={cn("peng-scene pointer-events-none overflow-hidden", className)}>
      <svg viewBox="0 0 1200 800" preserveAspectRatio="xMidYMax slice" className="absolute inset-0 h-full w-full">
        <defs>
          <linearGradient id="peng-sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" className="peng-sky-top" />
            <stop offset="1" className="peng-sky-bottom" />
          </linearGradient>
          <linearGradient id="peng-water" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" className="peng-water-top" />
            <stop offset="1" className="peng-water-bottom" />
          </linearGradient>
        </defs>
        <rect width="1200" height="800" fill="url(#peng-sky)" />
        <g className="peng-night" fill="#fff">
          {STARS.map((s, i) => (
            <circle key={i} cx={s.x} cy={s.y} r={s.r} opacity={0.7} />
          ))}
        </g>
        <g className="peng-aurora" fill="none" strokeLinecap="round">
          <path d="M -40 190 C 220 60, 420 250, 660 140 S 1050 60, 1260 170" stroke="#4ade9b" strokeWidth={46} />
          <path d="M -40 250 C 200 150, 470 300, 700 210 S 1040 150, 1260 240" stroke="#7aa2ff" strokeWidth={30} />
        </g>
        <circle className="peng-sun" cx={980} cy={120} r={44} />
        {/* góry lodowe na horyzoncie */}
        <path className="peng-ice-far" d="M 0 520 L 90 400 L 140 440 L 220 330 L 330 470 L 380 440 L 470 520 Z M 700 520 L 800 390 L 850 420 L 930 300 L 1040 450 L 1100 410 L 1200 520 Z" />
        <path className="peng-ice-shade" d="M 220 330 L 250 520 L 330 470 Z M 930 300 L 960 520 L 1040 450 Z" />
        <rect y="515" width="1200" height="285" fill="url(#peng-water)" />
        <path className="peng-wave" d="M -100 530 q 50 -14 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0 t 100 0" />
        {/* wieloryb wynurzający ogon */}
        <g className="peng-whale">
          <path d="M 560 560 C 566 532, 566 512, 540 496 C 524 486, 502 490, 492 482 C 520 468, 556 474, 572 494 C 588 474, 624 468, 652 482 C 642 490, 620 486, 604 496 C 578 512, 578 532, 584 560 Z" className="peng-whale-skin" />
        </g>
        <Fish y={640} size={1} dur={22} delay={-4} />
        <Fish y={690} size={0.7} dur={17} delay={-11} />
        <Fish y={730} size={1.2} dur={28} delay={-19} back />
        <Fish y={600} size={0.6} dur={19} delay={-2} back />
        <Fish y={765} size={0.8} dur={24} delay={-8} />
        {/* kry */}
        <g className="peng-floe">
          <path className="peng-ice" d="M -20 640 L 40 600 L 250 592 L 330 622 L 300 648 L 40 668 Z" />
          <path className="peng-ice-shade" d="M -20 640 L 40 668 L 300 648 L 330 622 L 322 660 L 296 690 L 46 706 L -20 674 Z" />
        </g>
        <g className="peng-floe" style={{ animationDelay: "-3s" }}>
          <path className="peng-ice" d="M 820 624 L 900 588 L 1140 590 L 1230 626 L 1150 652 L 880 656 Z" />
          <path className="peng-ice-shade" d="M 820 624 L 880 656 L 1150 652 L 1230 626 L 1220 668 L 1140 694 L 890 696 L 828 662 Z" />
          {/* foka wylegująca się na krze */}
          <g className="peng-seal">
            <path d="M 884 622 C 880 604, 896 588, 918 590 C 930 570, 960 570, 962 592 C 978 602, 1010 608, 1034 612 L 1054 600 L 1050 618 L 1062 628 L 1034 626 C 1000 636, 920 636, 884 622 Z" />
            <circle cx={936} cy={586} r={3} fill="#10131c" />
            <circle cx={950} cy={586} r={3} fill="#10131c" />
            <path d="M 938 596 q 5 4 10 0 M 934 594 l -18 -2 M 952 594 l 18 -2" stroke="#10131c" strokeWidth={1.2} fill="none" />
          </g>
        </g>
      </svg>
      {flock &&
        FLOCK.map((p) => (
          <div key={p.left} className="peng-waddle absolute" style={{ left: `${p.left}%`, bottom: `${p.bottom - 6}%`, width: `${p.width}%`, maxWidth: 96, minWidth: 34, animationDelay: `${p.delay}s` }}>
            <Penguin color={p.color} still viewBox="0 0 160 178" className="h-auto w-full" />
          </div>
        ))}
      {SNOW.map((s, i) => (
        <span key={i} className="peng-snow" style={{ left: `${s.left}%`, width: s.size, height: s.size, animationDuration: `${s.dur}s`, animationDelay: `${s.delay}s` }} />
      ))}
    </div>
  );
}
