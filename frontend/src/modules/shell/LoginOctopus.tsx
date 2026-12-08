import { useEffect, useRef, useState } from "react";
import { cn } from "@/shared/cn";

export type OctoMood = "idle" | "look-down" | "shy" | "oops" | "happy";

const mirror = (d: string) => d.replace(/(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)/g, (_, x, y) => `${240 - Number(x)} ${y}`);

/** Macki po bokach falują za głową, dwie przednie trzymają krawędź karty logowania. */
const SIDE_ARMS = [
  "M 82 78 C 60 70, 38 56, 22 66 C 10 74, 16 90, 30 84",
  "M 84 90 C 64 98, 44 92, 34 106 C 26 118, 38 128, 48 120",
  "M 90 98 C 80 114, 62 124, 42 128 C 28 131, 20 126, 24 118",
];
const GRIP = "M 98 100 C 92 112, 86 122, 88 132 C 90 142, 100 142, 101 135";

/** Spójna paleta ośmiornicy wyliczona z jednego odcienia (hsl) — stonowane, pastelowe nasycenia, żeby nie raziła w oczy; odcień losowany raz przy montażu, więc zmienia się z każdym odświeżeniem. */
export function octopusPalette(hue: number) {
  const h = Math.round(((hue % 360) + 360) % 360);
  return {
    bodyTop: `hsl(${h}, 58%, 85%)`,
    bodyBottom: `hsl(${h}, 46%, 57%)`,
    armTop: `hsl(${h}, 52%, 71%)`,
    armBottom: `hsl(${h}, 44%, 49%)`,
    cheek: `hsl(${h}, 62%, 61%)`,
    hand: `hsl(${h}, 54%, 65%)`,
    sucker: `hsl(${h}, 46%, 91%)`,
  };
}

/**
 * Ośmiornica ekranu logowania: oczy podążają za kursorem, przy polu loginu patrzy w dół, przy haśle zasłania
 * oczy mackami, po błędzie kręci głową, w trakcie logowania podskakuje. Kolor zmienia się z każdym
 * odświeżeniem strony. Tylko ozdoba (aria-hidden).
 */
export function LoginOctopus({ mood, className }: { mood: OctoMood; className?: string }) {
  const ref = useRef<SVGSVGElement>(null);
  const [look, setLook] = useState({ x: 0, y: 0 });
  const [hue] = useState(() => Math.floor(Math.random() * 360));
  const c = octopusPalette(hue);

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      const box = ref.current?.getBoundingClientRect();
      if (!box) return;
      const dx = e.clientX - (box.left + box.width / 2);
      const dy = e.clientY - (box.top + box.height * 0.4);
      const len = Math.hypot(dx, dy) || 1;
      const k = Math.min(1, len / 240);
      setLook({ x: (dx / len) * 3.6 * k, y: (dy / len) * 3.6 * k });
    };
    window.addEventListener("pointermove", onMove);
    return () => window.removeEventListener("pointermove", onMove);
  }, []);

  const eye = mood === "look-down" ? { x: 0, y: 3.8 } : mood === "happy" ? { x: 0, y: -1 } : look;
  const arms = [...SIDE_ARMS, ...SIDE_ARMS.map(mirror)];

  return (
    <svg ref={ref} viewBox="0 0 240 150" aria-hidden className={cn("login-octo pointer-events-none select-none overflow-visible", className)} data-mood={mood}>
      <defs>
        <linearGradient id="lo-body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={c.bodyTop} />
          <stop offset="1" stopColor={c.bodyBottom} />
        </linearGradient>
        <linearGradient id="lo-arm" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={c.armTop} />
          <stop offset="1" stopColor={c.armBottom} />
        </linearGradient>
        <radialGradient id="lo-shine" cx="0.35" cy="0.25" r="0.5">
          <stop offset="0" stopColor="#fff" stopOpacity="0.55" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <g className="login-octo-bounce">
        {arms.map((d, i) => (
          <path key={i} className="login-octo-arm" style={{ animationDelay: `${(i % 3) * -0.7 - (i >= 3 ? 0.35 : 0)}s`, transformOrigin: i < 3 ? "90px 90px" : "150px 90px" }} d={d} fill="none" stroke="url(#lo-arm)" strokeWidth={10} strokeLinecap="round" />
        ))}
        <g className="login-octo-head">
          <path d="M 120 8 C 162 8, 172 48, 166 74 C 162 92, 148 104, 120 104 C 92 104, 78 92, 74 74 C 68 48, 78 8, 120 8 Z" fill="url(#lo-body)" />
          <path d="M 120 8 C 162 8, 172 48, 166 74 C 162 92, 148 104, 120 104 C 92 104, 78 92, 74 74 C 68 48, 78 8, 120 8 Z" fill="url(#lo-shine)" />
          <circle cx={96} cy={30} r={4} fill="#fff" opacity={0.18} />
          <circle cx={146} cy={24} r={3} fill="#fff" opacity={0.18} />
          <circle cx={152} cy={40} r={5} fill="#fff" opacity={0.14} />
          <ellipse cx={92} cy={80} rx={8} ry={4.5} fill={c.cheek} opacity={0.45} />
          <ellipse cx={148} cy={80} rx={8} ry={4.5} fill={c.cheek} opacity={0.45} />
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
          {mood === "oops" ? (
            <ellipse cx={120} cy={88} rx={4} ry={5} fill="#1b1b2f" />
          ) : (
            <path d={mood === "happy" ? "M 110 84 Q 120 96, 130 84 Z" : "M 112 85 Q 120 92, 128 85"} fill={mood === "happy" ? "#1b1b2f" : "none"} stroke="#1b1b2f" strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" />
          )}
        </g>
        <path d={GRIP} fill="none" stroke="url(#lo-arm)" strokeWidth={10} strokeLinecap="round" />
        <path d={mirror(GRIP)} fill="none" stroke="url(#lo-arm)" strokeWidth={10} strokeLinecap="round" />
        <g className="login-octo-hands">
          <path d="M 92 104 C 84 92, 88 76, 104 66" fill="none" stroke="url(#lo-arm)" strokeWidth={11} strokeLinecap="round" />
          <circle cx={104} cy={64} r={13} fill={c.hand} />
          <path d="M 148 104 C 156 92, 152 76, 136 66" fill="none" stroke="url(#lo-arm)" strokeWidth={11} strokeLinecap="round" />
          <circle cx={136} cy={64} r={13} fill={c.hand} />
          {[98, 104, 110].map((x) => (
            <circle key={x} cx={x} cy={68} r={1.8} fill={c.sucker} />
          ))}
          {[130, 136, 142].map((x) => (
            <circle key={x} cx={x} cy={68} r={1.8} fill={c.sucker} />
          ))}
        </g>
      </g>
    </svg>
  );
}
