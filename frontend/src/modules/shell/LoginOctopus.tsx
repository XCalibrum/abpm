// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useId, useRef, useState, type ComponentType, type ReactNode, type RefObject } from "react";
import { cn } from "@/shared/cn";
import { DroneIcon } from "@/shared/drones";
import type { PenguinProps } from "@/shared/Penguin";
import { isCritterLook, useLook, usePhoto } from "@/shared/look";
import { PhotoFigure } from "@/shared/photo";
import { CRITTERS } from "@/shared/worlds";
import { NeuralOctopus } from "@/shared/NeuralOctopus";
import { useTheme } from "@/shared/theme";

export type OctoMood = "idle" | "look-down" | "shy" | "oops" | "happy" | "busy";

const mirror = (d: string) => d.replace(/(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)/g, (_, x, y) => `${240 - Number(x)} ${y}`);

/** Macki po bokach falują za głową, dwie przednie trzymają krawędź karty logowania. */
const SIDE_ARMS = [
  "M 82 78 C 60 70, 38 56, 22 66 C 10 74, 16 90, 30 84",
  "M 84 90 C 64 98, 44 92, 34 106 C 26 118, 38 128, 48 120",
  "M 90 98 C 80 114, 62 124, 42 128 C 28 131, 20 126, 24 118",
];
const GRIP = "M 98 100 C 92 112, 86 122, 88 132 C 90 142, 100 142, 101 135";

/** Wszystkie boczne maczugi (3 + odbite lustrzane) — to one są klikalne i machają na powitanie. */
const ARMS = [...SIDE_ARMS, ...SIDE_ARMS.map(mirror)];

/** Przyssawki wzdłuż macki (dwa odcinki Béziera ze ścieżki), coraz mniejsze ku końcówce. */
function suckersAlong(d: string) {
  const n = (d.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
  const at = (i: number) => [n[i * 2] ?? 0, n[i * 2 + 1] ?? 0] as const;
  const count = 9;
  return Array.from({ length: count }, (_, k) => {
    const u = 0.35 + (k / (count - 1)) * 1.6; // 0..2: który odcinek i gdzie na nim
    const seg = u < 1 ? 0 : 1;
    const t = u - seg;
    const p = [0, 1, 2, 3].map((j) => at(seg * 3 + j));
    const w = [(1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3];
    const point = (axis: 0 | 1) => Math.round(p.reduce((sum, q, j) => sum + q[axis] * (w[j] ?? 0), 0) * 10) / 10;
    return { x: point(0), y: point(1), r: Math.round((2.7 - (k / count) * 1.5) * 10) / 10 };
  });
}

/** Plamki na skórze głowy: x, y, promień (omijają oczy, policzki i usta). */
const SPOTS = [
  [100, 22, 4.5], [112, 15, 2.2], [91, 36, 3], [86, 50, 2], [133, 19, 3.4], [145, 32, 5],
  [156, 50, 3], [157, 66, 2.2], [83, 66, 2.6], [121, 30, 2.4], [108, 40, 1.6], [134, 42, 1.8],
] as const;

const HEAD = "M 120 8 C 162 8, 172 48, 166 74 C 162 92, 148 104, 120 104 C 92 104, 78 92, 74 74 C 68 48, 78 8, 120 8 Z";

/** Faza bocznej maczugi: idle = faluje, hiding = chowa się za głowę, showing = wstydliwie wraca. */
type ArmPhase = "idle" | "hiding" | "showing";

/** Po tylu milisekundach schowana maczuga wstydliwie wyłącza się z powrotem — jak raczki pieska po dotknięciu. */
const ARM_PEEK_BACK_MS = 2600;

/** Paleta kreskówkowej ośmiornicy z jednego odcienia (hsl): przygaszona, spokojna jak płaszcz pingwina. Odcień losowany raz przy montażu, więc zmienia się z każdym odświeżeniem. */
export function octopusPalette(hue: number) {
  const h = Math.round(((hue % 360) + 360) % 360);
  return {
    bodyTop: `hsl(${h}, 30%, 66%)`,
    bodyBottom: `hsl(${h}, 30%, 42%)`,
    armTop: `hsl(${h}, 28%, 54%)`,
    armBottom: `hsl(${h}, 30%, 36%)`,
    cheek: `hsl(350, 45%, 68%)`,
    hand: `hsl(${h}, 28%, 50%)`,
    sucker: `hsl(${h}, 26%, 84%)`,
    spot: `hsl(${h}, 30%, 28%)`,
  };
}

/** Kierunek patrzenia za kursorem (przesunięcie źrenic w jednostkach rysunku). */
function useGaze(ref: RefObject<Element | null>, active: boolean): { x: number; y: number } {
  const [gaze, setGaze] = useState({ x: 0, y: 0 });
  useEffect(() => {
    if (!active) return;
    const onMove = (e: PointerEvent) => {
      const box = ref.current?.getBoundingClientRect();
      if (!box) return;
      const dx = e.clientX - (box.left + box.width / 2);
      const dy = e.clientY - (box.top + box.height * 0.4);
      const len = Math.hypot(dx, dy) || 1;
      const k = Math.min(1, len / 240);
      setGaze({ x: (dx / len) * 3.6 * k, y: (dy / len) * 3.6 * k });
    };
    window.addEventListener("pointermove", onMove);
    return () => window.removeEventListener("pointermove", onMove);
  }, [ref, active]);
  return gaze;
}

/** Pingwin w miejscu małej ośmiornicy systemu (logowanie, zapis, przewodnik, formularz publiczny). */
function LoginPenguin({ Critter, mood, color, className }: { Critter: ComponentType<PenguinProps>; mood: OctoMood; color: string; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const gaze = useGaze(ref, true);
  return (
    <span ref={ref} aria-hidden className={cn("flex items-end justify-center", className)}>
      <Critter color={color} mood={mood} gaze={gaze} viewBox="0 -4 160 184" className="pointer-events-none h-full w-full" />
    </span>
  );
}

/**
 * Ośmiornica ekranu logowania: oczy podążają za kursorem, przy polu loginu patrzy w dół, przy haśle zasłania
 * oczy mackami, po błędzie kręci głową, w trakcie logowania podskakuje. Kolor zmienia się z każdym
 * odświeżeniem strony. Tylko ozdoba (aria-hidden).
 *
 * Interakcje: kliknięcie w głowę = machanie którąś macką na powitanie (po kolei, wszystkie sześć);
 * kliknięcie w mackę = chowa ją za siebie i się uśmiecha, a po chwili wstydliwie wypuszcza z powrotem.
 */
function SeaLoginOctopus({ mood, className, hue: fixedHue, still = false, overlay }: { mood: OctoMood; className?: string; hue?: number; still?: boolean; overlay?: ReactNode }) {
  const ref = useRef<SVGSVGElement>(null);
  // w Zatoce ośmiornic jest kilkanaście: bez śledzenia kursora
  const look = useGaze(ref, !still);
  const [randomHue] = useState(() => Math.floor(Math.random() * 360));
  const hue = fixedHue ?? randomHue;
  const [armPhases, setArmPhases] = useState<ArmPhase[]>(() => ARMS.map(() => "idle"));
  const [waving, setWaving] = useState<number | null>(null);
  const waveSeq = useRef(0);
  const timers = useRef<number[]>([]);
  const c = octopusPalette(hue);
  // Osobne identyfikatory gradientów: na ekranie bywają dwie ośmiornice (konto lokalne i domenowe), każda w swoim kolorze.
  const id = useId().replace(/:/g, "");

  // Timingi powrotu maczug czyscimy przy odmontowaniu, żeby nie strzelały po zamknięciu ekranu logowania.
  useEffect(() => () => { timers.current.forEach((id) => window.clearTimeout(id)); }, []);

  /** Klik w głowę: machnięcie którąś macką na powitanie — za każdym razem kolejną, w kręgu wszystkich sześciu. */
  const waveHello = () => setWaving(waveSeq.current++ % ARMS.length);

  /** Klik w mackę: chowa się za głowę (skurcz do nasady) i po chwili wstydliwie wraca — jak piesek schowujący raczki. */
  const pokeArm = (i: number) => {
    if (armPhases[i] !== "idle") return;
    if (waving === i) setWaving(null);
    setArmPhases((prev) => prev.map((p, idx) => (idx === i ? "hiding" : p)));
    timers.current.push(window.setTimeout(() => setArmPhases((prev) => prev.map((p, idx) => (idx === i ? "showing" : p))), ARM_PEEK_BACK_MS));
  };

  /** Koniec animacji maczugi: machanie kończy się po trzech trzepotach, powrót (showing) resetuje fazę do idle. */
  const armAnimEnd = (i: number) => {
    if (armPhases[i] === "showing") setArmPhases((prev) => prev.map((p, idx) => (idx === i ? "idle" : p)));
    else if (waving === i) setWaving(null);
  };

  const eye = mood === "look-down" ? { x: 0, y: 3.8 } : mood === "happy" ? { x: 0, y: -1 } : look;
  // Uśmiech, dopóki choć jedna maczuga chowa się za głową.
  const smiling = armPhases.some((p) => p !== "idle");
  // realistyczna: bez ust, nastrój widać w powiece (opada przy radości i zawstydzeniu)

  const suckers = (d: string) => (
    <g className="octo-detail" fill={c.sucker} stroke={c.spot} strokeWidth={0.6}>
      {suckersAlong(d).map((s, k) => (
        <circle key={k} cx={s.x} cy={s.y} r={s.r} />
      ))}
    </g>
  );
  const limb = (d: string) => (
    <>
      <path d={d} fill="none" stroke={`url(#${id}-arm)`} strokeWidth={11} strokeLinecap="round" />
      {suckers(d)}
    </>
  );

  return (
    <svg ref={ref} viewBox="0 0 240 150" aria-hidden className={cn("login-octo pointer-events-none select-none overflow-visible", className)} data-mood={mood}>
      <defs>
        <linearGradient id={`${id}-body`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={c.bodyTop} />
          <stop offset="1" stopColor={c.bodyBottom} />
        </linearGradient>
        <linearGradient id={`${id}-arm`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={c.armTop} />
          <stop offset="1" stopColor={c.armBottom} />
        </linearGradient>
        <radialGradient id={`${id}-shine`} cx="0.35" cy="0.25" r="0.5">
          <stop offset="0" stopColor="#fff" stopOpacity="0.55" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <g className="login-octo-bounce">
        {ARMS.map((d, i) => {
          const phase = armPhases[i];
          // Busy arms get animationDelay 0s inline — the idle phase-offset would otherwise start
          // the wave/hide/show animation mid-flight (inline style beats the class shorthand).
          const busy = waving === i || phase !== "idle";
          return (
            <g
              key={i}
              className={cn("login-octo-arm login-octo-clickable", waving === i && "login-octo-arm-wave", phase === "hiding" && "login-octo-arm-hide", phase === "showing" && "login-octo-arm-show")}
              style={{ animationDelay: busy ? "0s" : `${(i % 3) * -0.7 - (i >= 3 ? 0.35 : 0)}s`, transformOrigin: i < 3 ? "90px 90px" : "150px 90px" }}
              onClick={() => pokeArm(i)}
              onAnimationEnd={() => armAnimEnd(i)}
            >
              {limb(d)}
            </g>
          );
        })}
        <g className="login-octo-head login-octo-clickable" onClick={waveHello}>
          <path d={HEAD} fill={`url(#${id}-body)`} stroke={c.spot} strokeOpacity={0.35} strokeWidth={1} />
          <g className="octo-detail" fill={c.spot}>
            {SPOTS.map(([x, y, r]) => (
              <g key={`${x}-${y}`}>
                <circle cx={x} cy={y} r={r} opacity={0.28} />
                <circle cx={x - r * 0.25} cy={y - r * 0.25} r={r * 0.5} fill="#fff" opacity={0.3} />
              </g>
            ))}
          </g>
          <path d={HEAD} fill={`url(#${id}-shine)`} />
          <ellipse className="octo-detail" cx={92} cy={80} rx={8} ry={4.5} fill={c.cheek} opacity={0.45} />
          <ellipse className="octo-detail" cx={148} cy={80} rx={8} ry={4.5} fill={c.cheek} opacity={0.45} />
          <g className="login-octo-eyes">
            <ellipse cx={104} cy={64} rx={11} ry={12} fill="#fff" />
            <ellipse cx={136} cy={64} rx={11} ry={12} fill="#fff" />
            <g style={{ transform: `translate(${eye.x}px, ${eye.y}px)`, transition: "transform 120ms ease-out" }}>
              <circle cx={104} cy={65} r={6} fill="#1b1b2f" />
              <circle cx={136} cy={65} r={6} fill="#1b1b2f" />
              <circle cx={106.5} cy={62.5} r={2} fill="#fff" />
              <circle cx={138.5} cy={62.5} r={2} fill="#fff" />
            </g>
          </g>
          {smiling || mood === "happy" ? (
            <path d="M 110 84 Q 120 96, 130 84 Z" fill="#1b1b2f" stroke="#1b1b2f" strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" />
          ) : mood === "oops" ? (
            <ellipse cx={120} cy={88} rx={4} ry={5} fill="#1b1b2f" />
          ) : (
            <path d="M 112 85 Q 120 92, 128 85" fill="none" stroke="#1b1b2f" strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" />
          )}
        </g>
        {limb(GRIP)}
        {limb(mirror(GRIP))}
        <g className="login-octo-hands">
          <path d="M 92 104 C 84 92, 88 76, 104 66" fill="none" stroke={`url(#${id}-arm)`} strokeWidth={11} strokeLinecap="round" />
          <circle cx={104} cy={64} r={13} fill={c.hand} />
          <path d="M 148 104 C 156 92, 152 76, 136 66" fill="none" stroke={`url(#${id}-arm)`} strokeWidth={11} strokeLinecap="round" />
          <circle cx={136} cy={64} r={13} fill={c.hand} />
          {[98, 104, 110].map((x) => (
            <circle key={x} cx={x} cy={68} r={1.8} fill={c.sucker} />
          ))}
          {[130, 136, 142].map((x) => (
            <circle key={x} cx={x} cy={68} r={1.8} fill={c.sucker} />
          ))}
        </g>
        {overlay}
      </g>
    </svg>
  );
}

/** Odcień (0..360) na `r,g,b` dla siatki neuro (jasność dobrana do motywu). */
export function hueRgb(hue: number, dark: boolean): string {
  const h = (((hue % 360) + 360) % 360) / 360;
  const s = 0.75;
  const l = dark ? 0.65 : 0.45;
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const ch = (t0: number) => {
    const t = (t0 + 1) % 1;
    const v = t < 1 / 6 ? p + (q - p) * 6 * t : t < 1 / 2 ? q : t < 2 / 3 ? p + (q - p) * (2 / 3 - t) * 6 : p;
    return Math.round(v * 255);
  };
  return `${ch(h + 1 / 3)},${ch(h)},${ch(h - 1 / 3)}`;
}

type LoginOctopusProps = Parameters<typeof SeaLoginOctopus>[0];

/** W stylu „neuro” małe ośmiornice systemu (zapis, obecność, śledzenie uruchomień) to siatka neuronowa; */
export function LoginOctopus(props: LoginOctopusProps) {
  const look = useLook();
  const { resolved } = useTheme();
  const [randomHue] = useState(() => Math.floor(Math.random() * 360));
  const photo = usePhoto();
  if (photo && !isCritterLook(look)) return <LoginPenguin Critter={PhotoFigure} mood={props.mood} color={`rgb(${hueRgb(props.hue ?? randomHue, resolved === "dark")})`} className={props.className} />;
  if (isCritterLook(look)) return <LoginPenguin Critter={CRITTERS[look].Character} mood={props.mood} color={`rgb(${hueRgb(props.hue ?? randomHue, resolved === "dark")})`} className={props.className} />;
  if (look === "sea") return <SeaLoginOctopus {...props} />;
  const { mood, hue = randomHue, className } = props;
  if (look === "drones") return <DroneIcon className={cn("pointer-events-none", className)} color={mood === "happy" ? "#22c55e" : `rgb(${hueRgb(hue, resolved === "dark")})`} busy={mood === "busy"} alert={mood === "oops"} />;
  const energy = mood === "busy" ? 0.75 : mood === "happy" ? 0.45 : 0.16;
  return <NeuralOctopus className={cn("pointer-events-none", className)} rgb={hueRgb(hue, resolved === "dark")} energy={energy} tone={mood === "oops" ? "hit" : "normal"} burst={mood === "happy" ? 1 : 0} />;
}
