// SPDX-License-Identifier: LicenseRef-ABPM
import { BookOpen, Sparkles, Wrench, type LucideIcon } from "lucide-react";
import type { ComponentProps } from "react";
import { calmColor } from "@/shared/calm";
import { cn } from "@/shared/cn";
import { TowerIcon } from "@/shared/drones";
import { isCritterLook, photoUrl, useLook, usePhoto, type Look } from "@/shared/look";
import { PhotoFigure } from "@/shared/photo";
import { CRITTERS } from "@/shared/worlds";
import { Shapes } from "@/shared/worlds/Mascot";
import { TASKS, type WorldId } from "@/shared/worlds/mascots";
import { glowRgb, NeuralOctopus } from "@/shared/NeuralOctopus";
import { type Season, useSeason } from "@/shared/season";
import { useTheme } from "@/shared/theme";
import type { AvatarColor, ModelAlias } from "./agentsApi";
import { AVATAR_HEX } from "./AgentAvatar";
import type { OctopusAccessory, OctopusEyes } from "./octopusLook";

const ARM_PATHS = [
  { sx: 55, sy: 36, c1x: 38, c1y: 22, c2x: 20, c2y: 10, ex: 13, ey: 20, c3x: 6, c3y: 31, x: 15, y: 38 },
  { sx: 44, sy: 51, c1x: 24, c1y: 43, c2x: 8, c2y: 41, ex: 8, ey: 57, c3x: 8, c3y: 69, x: 22, y: 69 },
  { sx: 46, sy: 67, c1x: 23, c1y: 77, c2x: 14, c2y: 92, ex: 25, ey: 103, c3x: 34, c3y: 112, x: 40, y: 101 },
  { sx: 62, sy: 81, c1x: 53, c1y: 97, c2x: 46, c2y: 112, ex: 52, ey: 126, c3x: 57, c3y: 136, x: 66, y: 128 },
  { sx: 98, sy: 81, c1x: 107, c1y: 97, c2x: 114, c2y: 112, ex: 108, ey: 126, c3x: 103, c3y: 136, x: 94, y: 128 },
  { sx: 114, sy: 67, c1x: 137, c1y: 77, c2x: 146, c2y: 92, ex: 135, ey: 103, c3x: 126, c3y: 112, x: 120, y: 101 },
  { sx: 116, sy: 51, c1x: 136, c1y: 43, c2x: 152, c2y: 41, ex: 152, ey: 57, c3x: 152, c3y: 69, x: 138, y: 69 },
  { sx: 105, sy: 36, c1x: 122, c1y: 22, c2x: 140, c2y: 10, ex: 147, ey: 20, c3x: 154, c3y: 31, x: 145, y: 38 },
] as const;

/** Macki otaczają głowę z boków, a dwie środkowe oplatają ją od dołu. */
function arm(a: (typeof ARM_PATHS)[number]) {
  const d = `M ${a.sx} ${a.sy} C ${a.c1x} ${a.c1y}, ${a.c2x} ${a.c2y}, ${a.ex} ${a.ey} S ${a.c3x} ${a.c3y}, ${a.x} ${a.y}`;
  return { d, x: a.x, y: a.y };
}

/** Opus — korona (najmocniejszy model). */
function Crown() {
  return (
    <g className="octo-pop">
      <path d="M 60 4 L 62 -18 L 71 -6 L 80 -24 L 89 -6 L 98 -18 L 100 4 Z" fill="#f5b301" stroke="#b98400" strokeWidth={1.5} strokeLinejoin="round" />
      <circle cx={80} cy={-24} r={3} fill="#e53935" />
      <circle cx={62} cy={-18} r={2.2} fill="#1e88e5" />
      <circle cx={98} cy={-18} r={2.2} fill="#43a047" />
    </g>
  );
}

/** Haiku — błyskawica (szybki, lekki model). */
function Bolt() {
  return <path className="octo-pop" d="M 85 -28 L 72 -8 L 80 -8 L 75 6 L 90 -14 L 81 -14 L 88 -28 Z" fill="#ffd43b" stroke="#c99a00" strokeWidth={1.5} strokeLinejoin="round" />;
}

/** Sonnet — nutka (zrównoważony model). */
function Note() {
  return (
    <g className="octo-pop" fill="#5c6bc0">
      <ellipse cx={74} cy={-4} rx={5} ry={4} transform="rotate(-20 74 -4)" />
      <path d="M 78.5 -5 L 78.5 -22 L 90 -18 L 90 -14 L 81 -17 L 81 -5 Z" />
    </g>
  );
}

/** Wiedza — mózg z widocznymi żyłkami pod przezroczystą kopułą głowy. */
function Brain() {
  return (
    <g>
      <path d="M 80 14 C 70 8, 56 12, 56 24 C 50 28, 52 38, 60 40 C 64 46, 74 46, 80 42 C 86 46, 96 46, 100 40 C 108 38, 110 28, 104 24 C 104 12, 90 8, 80 14 Z" fill="#f8b4c8" stroke="#d81b60" strokeWidth={1.5} />
      <g fill="none" stroke="#c2185b" strokeWidth={1.2} strokeLinecap="round" className="octo-pulse">
        <path d="M 80 15 L 80 42" />
        <path d="M 62 22 C 66 26, 70 22, 74 26 S 72 34, 76 36" />
        <path d="M 58 32 C 62 30, 64 36, 68 34" />
        <path d="M 98 22 C 94 26, 90 22, 86 26 S 88 34, 84 36" />
        <path d="M 102 32 C 98 30, 96 36, 92 34" />
        <path d="M 66 16 C 68 19, 72 17, 73 20" />
        <path d="M 94 16 C 92 19, 88 17, 87 20" />
      </g>
    </g>
  );
}

/** Skille — iskry wokół głowy (do trzech). */
function Sparks({ count }: { count: number }) {
  const at = [
    [34, 20],
    [128, 16],
    [124, 52],
  ] as const;
  return (
    <g fill="#ffca28">
      {at.slice(0, Math.min(3, count)).map(([x, y], i) => (
        <path key={i} className="octo-twinkle" style={{ animationDelay: `${i * 0.5}s`, transformOrigin: `${x}px ${y}px` }} d={`M ${x} ${y - 7} Q ${x + 1.5} ${y - 1.5} ${x + 7} ${y} Q ${x + 1.5} ${y + 1.5} ${x} ${y + 7} Q ${x - 1.5} ${y + 1.5} ${x - 7} ${y} Q ${x - 1.5} ${y - 1.5} ${x} ${y - 7} Z`} />
      ))}
    </g>
  );
}

/** Zadania jako statki: małe łódki wpływają od krawędzi do ośmiornicy i znikają (do sześciu naraz). */
function Ships({ count }: { count: number }) {
  const from = [
    [-6, 30],
    [-6, 100],
    [176, 40],
    [176, 110],
    [30, 190],
    [140, 190],
  ] as const;
  return (
    <g aria-hidden data-testid="octo-ships">
      {from.slice(0, Math.min(6, Math.max(0, count))).map(([x, y], i) => (
        <g key={i} className="octo-ship" style={{ ["--sx" as string]: `${x - 80}px`, ["--sy" as string]: `${y - 80}px`, animationDelay: `${i * 0.6}s` }}>
          <path d="M 76 82 L 84 82 L 82 86 L 78 86 Z" fill="#5f6368" />
          <path d="M 80 74 L 80 82 M 80 74 L 85 80 L 80 80" stroke="#5f6368" strokeWidth={1} fill="#fff" />
        </g>
      ))}
    </g>
  );
}

/** Zapominalski — dymek ze znakiem zapytania. */
function Forgetful() {
  return (
    <g className="octo-float">
      <circle cx={118} cy={78} r={2.5} fill="#fff" stroke="#9aa0a6" strokeWidth={1} />
      <circle cx={126} cy={70} r={4} fill="#fff" stroke="#9aa0a6" strokeWidth={1} />
      <ellipse cx={142} cy={52} rx={15} ry={12} fill="#fff" stroke="#9aa0a6" strokeWidth={1.2} />
      <text x={142} y={58} textAnchor="middle" fontSize={17} fontWeight={700} fill="#5f6368" fontFamily="system-ui, sans-serif">
        ?
      </text>
    </g>
  );
}

/** Anonimizacja — maseczka na ustach. */
function Mask() {
  return (
    <g>
      <path d="M 52 66 L 44 62 M 108 66 L 116 62" stroke="#cfd8dc" strokeWidth={2} strokeLinecap="round" />
      <path d="M 54 64 Q 80 60, 106 64 L 104 78 Q 80 86, 56 78 Z" fill="#e3f2fd" stroke="#90a4ae" strokeWidth={1.2} />
      <path d="M 58 69 Q 80 66, 102 69 M 58 74 Q 80 72, 102 74" fill="none" stroke="#90a4ae" strokeWidth={0.9} />
    </g>
  );
}

/**
 * Dodatek sezonowy na głowie: czapka Mikołaja (Wigilia) albo kurczaczek (Wielkanoc). Gdy wykonawca nosi czapkę,
 * kurczaczek siada obok niej (`beside`), a czapka Mikołaja ustępuje świątecznej wersji czapki wykonawcy.
 */
export function SeasonAccessory({ season, beside = false }: { season: Season; beside?: boolean }) {
  if (season === "christmas") {
    return (
      <g transform="rotate(-14 72 10)" data-season-accessory="christmas">
        <path d="M 50 16 Q 56 -18, 90 -8 Q 98 -4, 100 10 Q 80 4, 50 16 Z" fill="#d32f2f" stroke="#9a1f1f" strokeWidth={1.2} strokeLinejoin="round" />
        <path d="M 48 14 Q 76 6, 102 12 L 102 22 Q 76 15, 48 24 Z" fill="#fafafa" stroke="#cfd8dc" strokeWidth={1} />
        <circle cx={96} cy={-4} r={6} fill="#fafafa" stroke="#cfd8dc" strokeWidth={1} />
      </g>
    );
  }
  if (season === "easter") {
    return (
      <g transform={beside ? "translate(76 -8)" : "translate(62 -10)"} data-season-accessory="easter">
        <ellipse cx={18} cy={14} rx={16} ry={14} fill="#ffe45e" stroke="#e0b800" strokeWidth={1.2} />
        <path d="M 18 1 Q 16 -6, 20 -8 M 14 2 Q 10 -4, 13 -7" stroke="#e0b800" strokeWidth={1.5} fill="none" strokeLinecap="round" />
        <path d="M 31 12 L 40 15 L 31 18 Z" fill="#f08a24" />
        <circle cx={24} cy={10} r={2} fill="#3a2a10" />
        <path d="M 6 20 Q 2 18, 4 12" stroke="#e0b800" strokeWidth={1.2} fill="none" strokeLinecap="round" />
      </g>
    );
  }
  return null;
}

/**
 * Dodatek wykonawcy razem z sezonowym. Wybrany dodatek jest zawsze widoczny: rysujemy go na wierzchu, a w Wigilię
 * czapka wykonawcy dostaje białe futerko i pompon zamiast czapki Mikołaja.
 */
export function WornAccessory({ kind }: { kind: OctopusAccessory }) {
  const season = useSeason();
  const hat = kind === "hat";
  const festive = hat && season === "christmas";
  return (
    <>
      {!festive && <SeasonAccessory season={season} beside={hat} />}
      <Accessory kind={kind} festive={festive} />
    </>
  );
}

/** Dodatek wykonawcy (CLI): okulary na oczach, czapka z boku głowy, słuchawki, muszka pod buzią. */
export function Accessory({ kind, festive = false }: { kind: OctopusAccessory; festive?: boolean }) {
  if (kind === "glasses") {
    return (
      <g fill="none" stroke="#263238" strokeWidth={2.2} data-accessory="glasses">
        <circle cx={67} cy={56} r={10} />
        <circle cx={93} cy={56} r={10} />
        <path d="M 77 55 Q 80 52, 83 55 M 57 54 L 46 50 M 103 54 L 114 50" strokeLinecap="round" />
      </g>
    );
  }
  if (kind === "hat") {
    // czapka tak duża jak sezonowa, żeby było ją widać także obok kurczaczka
    const trim = festive ? "#fafafa" : "#ffd54f";
    return (
      <g transform="rotate(-18 56 16)" data-accessory="hat" data-festive={festive || undefined}>
        <path d="M 38 16 L 56 -26 L 74 16 Z" fill="#7e57c2" stroke="#4527a0" strokeWidth={1.6} strokeLinejoin="round" />
        {festive ? <path d="M 36 16 L 76 16" stroke="#fafafa" strokeWidth={8} strokeLinecap="round" /> : <path d="M 45 1 L 67 1" stroke={trim} strokeWidth={3.5} strokeLinecap="round" />}
        {festive && <path d="M 36 16 L 76 16" stroke="#cfd8dc" strokeWidth={1} fill="none" transform="translate(0 4)" />}
        <circle cx={56} cy={-27} r={festive ? 6.5 : 4.5} fill={trim} stroke={festive ? "#cfd8dc" : "#c99a00"} strokeWidth={1} />
      </g>
    );
  }
  if (kind === "headphones") {
    return (
      <g data-accessory="headphones">
        <path d="M 40 52 C 38 6, 122 6, 120 52" fill="none" stroke="#37474f" strokeWidth={4} strokeLinecap="round" />
        <rect x={34} y={44} width={11} height={22} rx={5} fill="#546e7a" stroke="#263238" strokeWidth={1.5} />
        <rect x={115} y={44} width={11} height={22} rx={5} fill="#546e7a" stroke="#263238" strokeWidth={1.5} />
      </g>
    );
  }
  if (kind === "bowtie") {
    return (
      <g data-accessory="bowtie">
        <path d="M 80 88 L 62 78 L 62 98 Z M 80 88 L 98 78 L 98 98 Z" fill="#e53935" stroke="#b71c1c" strokeWidth={1.5} strokeLinejoin="round" />
        <circle cx={80} cy={88} r={3.5} fill="#b71c1c" />
      </g>
    );
  }
  return null;
}

/** Wygląd oczu: śpiące mają opuszczone powieki, gwiazdki zastępują źrenice. */
export function EyeStyle({ eyes, fill, transform }: { eyes: OctopusEyes; fill: string; transform?: string }) {
  if (eyes === "sleepy") {
    return (
      <g data-eyes="sleepy" transform={transform}>
        <path d="M 60 56 A 7 7 0 0 1 74 56 Z M 86 56 A 7 7 0 0 1 100 56 Z" fill={fill} />
        <path d="M 60 56 L 74 56 M 86 56 L 100 56" stroke="#1b1b1b" strokeWidth={1.6} strokeLinecap="round" />
      </g>
    );
  }
  if (eyes === "star") {
    const star = (cx: number, cy: number) => `M ${cx} ${cy - 5.5} L ${cx + 1.6} ${cy - 1.7} L ${cx + 5.5} ${cy - 1.5} L ${cx + 2.5} ${cy + 1} L ${cx + 3.5} ${cy + 5} L ${cx} ${cy + 2.8} L ${cx - 3.5} ${cy + 5} L ${cx - 2.5} ${cy + 1} L ${cx - 5.5} ${cy - 1.5} L ${cx - 1.6} ${cy - 1.7} Z`;
    return <path data-eyes="star" transform={transform} d={`${star(67, 56)} ${star(93, 56)}`} fill="#ffb300" stroke="#c77800" strokeWidth={0.8} strokeLinejoin="round" />;
  }
  return null;
}

/** Macka uderzająca w statek: zamach 250 ms, uderzenie 120 ms, powrót 300 ms (animacja `octo-strike`). */
function Strike({ x, y, color }: { x: number; y: number; color: string }) {
  const right = x >= 0;
  const bx = right ? 116 : 44;
  const by = 51;
  const tx = 80 + x;
  const ty = 60 + y;
  const cx = (bx + tx) / 2 + (right ? 14 : -14);
  const cy = Math.min(by, ty) - 18;
  return <path className="octo-strike" pathLength={1} d={`M ${bx} ${by} Q ${cx} ${cy}, ${tx} ${ty}`} fill="none" stroke={color} strokeWidth={9} strokeLinecap="round" />;
}

/**
 * Dekoracja strony agenta: ośmiornica pokazuje konfigurację agenta — macki „trzymają” możliwości (skille,
 * narzędzia, wiedza), model to korona (Opus), nutka (Sonnet) albo błyskawica (Haiku), wiedza — mózg z żyłkami,
 * skille — iskry, zapominalski — dymek „?”, anonimizacja — maseczka na ustach. Tylko ozdoba: ukryta przed
 * czytnikami; animacje wyłącza `prefers-reduced-motion`.
 */
function SvgOctopus({
  color,
  skills,
  tools,
  knowledge,
  model = "sonnet",
  memory = "remember",
  anonymize = false,
  accessory = "none",
  eyes = "normal",
  load,
  tasks = 0,
  variant = "arms",
  strike,
  state = "idle",
  className,
}: {
  color: AvatarColor;
  skills: number;
  tools: number;
  knowledge: number;
  model?: ModelAlias;
  memory?: "remember" | "forget";
  anonymize?: boolean;
  /** wygląd wykonawcy agenta (ustawiany w Ustawieniach dla każdego CLI) */
  accessory?: OctopusAccessory;
  eyes?: OctopusEyes;
  /** obciążenie 0..1 (aktywne zadania względem limitu): szybszy ruch i więcej aktywnych macek; brak = ozdoba bez reakcji */
  load?: number;
  /** liczba zadań w toku i w kolejce (statki w wariancie „ships”) */
  tasks?: number;
  variant?: "arms" | "ships";
  /** uderzenie macką w punkt (jednostki rysunku względem środka głowy), `key` rośnie przy każdym uderzeniu (Zatoka) */
  strike?: { x: number; y: number; key: number };
  /** reakcja na zdarzenia: patrzy (aiming) albo drży po trafieniu (hit) */
  state?: "idle" | "aiming" | "hit";
  className?: string;
}) {
  const busy = load !== undefined;
  const level = Math.max(0, Math.min(1, load ?? 0));
  // w spoczynku wolne falowanie, przy pełnym obciążeniu kilkukrotnie szybciej
  const swaySec = busy ? 4 - level * 3.2 : undefined;
  const bobSec = busy ? 3.2 - level * 2.2 : undefined;
  const active = busy && variant === "arms" ? Math.ceil(level * ARM_PATHS.length) : 0;
  const fill = calmColor(color);
  const held: LucideIcon[] = [...Array<LucideIcon>(skills).fill(Sparkles), ...Array<LucideIcon>(tools).fill(Wrench), ...Array<LucideIcon>(knowledge).fill(BookOpen)].slice(0, ARM_PATHS.length);
  // Najpierw zajmujemy symetryczne macki po bokach, potem te bliżej dołu.
  const order = [1, 6, 2, 5, 3, 4, 0, 7];
  const iconAt = new Map(held.map((Icon, n) => [order[n] ?? n, Icon]));
  const scale = model === "haiku" ? 0.86 : model === "opus" ? 1.06 : 1;
  return (
    <svg viewBox="0 -30 170 220" aria-hidden className={cn("pointer-events-none select-none overflow-visible", className)} data-model={model} data-memory={memory} data-accessory={accessory === "none" ? undefined : accessory} data-eyes={eyes === "normal" ? undefined : eyes} data-load={busy ? level.toFixed(2) : undefined} data-variant={busy ? variant : undefined} data-state={state === "idle" ? undefined : state}>
      <g transform={`translate(80 96) scale(${scale}) translate(-80 -96)`}>
        <g className="octo-sway" style={swaySec ? { animationDuration: `${swaySec}s` } : undefined}>
          {ARM_PATHS.map((path, i) => {
            const a = arm(path);
            const Icon = iconAt.get(i);
            return (
              <g key={i} opacity={Icon || i < active ? 1 : 0.35} data-active={i < active ? "true" : undefined}>
                <path d={a.d} fill="none" stroke={fill} strokeWidth={8} strokeLinecap="round" />
                {Icon && (
                  <>
                    <circle cx={a.x} cy={a.y} r={10} fill={fill} />
                    <Icon x={a.x - 6} y={a.y - 6} width={12} height={12} color="#fff" strokeWidth={2.5} />
                  </>
                )}
              </g>
            );
          })}
        </g>
        <g className={state === "hit" ? "octo-shake" : state === "aiming" ? "octo-aim" : undefined}>
        <g className="octo-bob" style={bobSec ? { animationDuration: `${bobSec}s` } : undefined}>
          <path d="M 80 6 C 116 6, 124 40, 118 62 C 114 76, 104 86, 80 86 C 56 86, 46 76, 42 62 C 36 40, 44 6, 80 6 Z" fill={fill} stroke="#c3d2e4" strokeOpacity={0.6} strokeWidth={1.4} />
          <ellipse cx={56} cy={68} rx={5} ry={3} fill="#ff8fa3" opacity={0.35} />
          <ellipse cx={104} cy={68} rx={5} ry={3} fill="#ff8fa3" opacity={0.35} />
          {knowledge > 0 && <Brain />}
          {model === "opus" && <Crown />}
          {model === "haiku" && <Bolt />}
          {model === "sonnet" && <Note />}
          <g className="octo-blink" style={{ transformOrigin: "80px 58px" }}>
            <circle cx={67} cy={56} r={7} fill="#fff" />
            <circle cx={93} cy={56} r={7} fill="#fff" />
            {eyes !== "star" && (
              <>
                <circle cx={memory === "forget" ? 69 : 68.5} cy={memory === "forget" ? 53.5 : 57.5} r={3.5} fill="#1b1b1b" />
                <circle cx={memory === "forget" ? 95 : 94.5} cy={memory === "forget" ? 53.5 : 57.5} r={3.5} fill="#1b1b1b" />
              </>
            )}
            <EyeStyle eyes={eyes} fill={fill} />
          </g>
          {anonymize ? <Mask /> : <path d="M 72 70 Q 80 77, 88 70" fill="none" stroke="#1b1b1b" strokeWidth={2.2} strokeLinecap="round" />}
          <WornAccessory kind={accessory} />
          {skills > 0 && <Sparks count={skills} />}
        </g>
        </g>
        {strike && <Strike key={strike.key} x={strike.x} y={strike.y} color={fill} />}
        {memory === "forget" && <Forgetful />}
        {busy && variant === "ships" && <Ships count={tasks} />}
      </g>
    </svg>
  );
}

/** Miejsca na umiejętności, narzędzia i wiedzę wokół pingwina: najpierw przy skrzydłach, potem niżej. */
const BADGES = [[14, 82], [146, 82], [8, 111], [152, 111], [13, 140], [147, 140], [32, 163], [128, 163]] as const;

/** Zadania jako ryby: małe rybki płyną od krawędzi do pingwina (do sześciu naraz). */
function Fishes({ count }: { count: number }) {
  const from = [[-8, 30], [-8, 110], [168, 40], [168, 120], [30, 182], [130, 182]] as const;
  return (
    <g aria-hidden data-testid="octo-ships">
      {from.slice(0, Math.min(6, Math.max(0, count))).map(([x, y], i) => (
        <g key={i} className="octo-ship" style={{ ["--sx" as string]: `${x - 80}px`, ["--sy" as string]: `${y - 80}px`, animationDelay: `${i * 0.6}s` }}>
          <path d="M 73 80 C 77 75, 84 75, 88 80 C 84 85, 77 85, 73 80 Z M 74 80 L 68 76 L 68 84 Z" fill="#f59f1b" stroke="#b96d00" strokeWidth={0.8} />
          <circle cx={84} cy={79} r={1} fill="#10131c" />
        </g>
      ))}
    </g>
  );
}

/** Zadania w trybie fotorealistycznym: to samo miejsce i ruch co rysunkowe, do sześciu naraz. */
function PhotoTasks({ look, count }: { look: Look; count: number }) {
  const from = [[-8, 30], [-8, 110], [168, 40], [168, 120], [30, 182], [130, 182]] as const;
  return (
    <g aria-hidden data-testid="octo-ships">
      {from.slice(0, Math.min(6, Math.max(0, count))).map(([x, y], i) => (
        <g key={i} className="octo-ship" style={{ ["--sx" as string]: `${x - 80}px`, ["--sy" as string]: `${y - 80}px`, animationDelay: `${i * 0.6}s` }}>
          <image href={photoUrl("task", look)} x={62} y={66} width={36} height={27} />
        </g>
      ))}
    </g>
  );
}

/** Zadania stylów z danych (meteoryty, asteroidy i UFO, ogniste potwory, leśne jedzenie, myszy, kości), do sześciu naraz. */
function WorldTasks({ world, color, count }: { world: WorldId; color: string; count: number }) {
  const from = [[-8, 30], [-8, 110], [168, 40], [168, 120], [30, 182], [130, 182]] as const;
  const kinds = TASKS[world];
  return (
    <g aria-hidden data-testid="octo-ships">
      {from.slice(0, Math.min(6, Math.max(0, count))).map(([x, y], i) => (
        <g key={i} className="octo-ship" style={{ ["--sx" as string]: `${x - 80}px`, ["--sy" as string]: `${y - 80}px`, animationDelay: `${i * 0.6}s` }}>
          {/* meteoryt leci ogonem na zewnątrz, mysz biegnie głową do środka */}
          <g transform={`translate(80 80) scale(${(world === "volcano" || world === "cats") && x > 80 ? -0.55 : 0.55} 0.55)`}>
            <Shapes shapes={kinds[i % kinds.length] ?? []} color={color} />
          </g>
        </g>
      ))}
    </g>
  );
}

/** Zadania jako skarabeusze idące od krawędzi do wielbłąda (do sześciu naraz). */
function Scarabs({ count }: { count: number }) {
  const from = [[-8, 30], [-8, 110], [168, 40], [168, 120], [30, 182], [130, 182]] as const;
  return (
    <g aria-hidden data-testid="octo-ships">
      {from.slice(0, Math.min(6, Math.max(0, count))).map(([x, y], i) => (
        <g key={i} className="octo-ship" style={{ ["--sx" as string]: `${x - 80}px`, ["--sy" as string]: `${y - 80}px`, animationDelay: `${i * 0.6}s` }}>
          <path d="M 74 75 L 71 71 M 80 74 L 80 70 M 86 75 L 89 71 M 74 85 L 71 89 M 80 86 L 80 90 M 86 85 L 89 89" stroke="#2b2118" strokeWidth={1.6} strokeLinecap="round" />
          <circle cx={90} cy={80} r={4} fill="#2b2118" />
          <ellipse cx={80} cy={80} rx={9} ry={7} fill="#2f8f78" stroke="#c99a35" strokeWidth={1.2} />
          <path d="M 71 80 L 89 80" stroke="#c99a35" strokeWidth={1} />
        </g>
      ))}
    </g>
  );
}

/**
 * Styl `penguins` (i `egypt`, z wielbłądem): pingwin pokazuje to samo co ośmiornica. Skille, narzędzia i wiedza to plakietki przy skrzydłach,
 * model to korona, nutka albo błyskawica, praca to szybsze machanie, zadania to ryby.
 */
function PenguinAgent({ color, skills, tools, knowledge, model = "sonnet", memory = "remember", anonymize = false, accessory = "none", eyes = "normal", load, tasks = 0, variant = "arms", strike, state = "idle", className, look }: ComponentProps<typeof SvgOctopus> & { look: Look }) {
  const photo = usePhoto();
  // w trybie fotorealistycznym także style bez rysunkowej postaci (morski, neuronowy, drony) mają zdjęcie
  const { Character: Critter, strike: strikeColor } = isCritterLook(look) ? CRITTERS[look] : { Character: PhotoFigure, strike: "#dff1ff" };
  const busy = load !== undefined;
  const level = Math.max(0, Math.min(1, load ?? 0));
  const fill = AVATAR_HEX[color];
  const held: LucideIcon[] = [...Array<LucideIcon>(skills).fill(Sparkles), ...Array<LucideIcon>(tools).fill(Wrench), ...Array<LucideIcon>(knowledge).fill(BookOpen)].slice(0, BADGES.length);
  const scale = model === "haiku" ? 0.86 : model === "opus" ? 1.04 : 1;
  return (
    <svg viewBox="-5 -30 170 215" aria-hidden className={cn("pointer-events-none select-none overflow-visible", className)} data-model={model} data-memory={memory} data-accessory={accessory === "none" ? undefined : accessory} data-eyes={eyes === "normal" ? undefined : eyes} data-load={busy ? level.toFixed(2) : undefined} data-variant={busy ? variant : undefined} data-state={state === "idle" ? undefined : state}>
      <g transform={`translate(80 96) scale(${scale}) translate(-80 -96)`}>
        <g className={state === "hit" ? "octo-shake" : state === "aiming" ? "octo-aim" : undefined}>
          <Critter color={fill} viewBox="0 -30 160 210" box={{ x: 0, y: -30, width: 160, height: 210 }} flapSec={busy && level > 0 ? 1.4 - level : undefined} eyes={<EyeStyle eyes={eyes} fill="#141b2b" />} hidePupils={eyes === "star"}>
            {knowledge > 0 && <Brain />}
            {model === "opus" && <Crown />}
            {model === "haiku" && <Bolt />}
            {model === "sonnet" && <Note />}
            {anonymize && <Mask />}
            <WornAccessory kind={accessory} />
            {skills > 0 && <Sparks count={skills} />}
          </Critter>
        </g>
        {held.map((Icon, i) => {
          const [x, y] = BADGES[i] ?? BADGES[0];
          return (
            <g key={i} className="octo-float" style={{ animationDelay: `${i * -0.35}s` }}>
              <circle cx={x} cy={y} r={11} fill={fill} stroke="#fff" strokeWidth={1.5} />
              <Icon x={x - 6} y={y - 6} width={12} height={12} color="#fff" strokeWidth={2.5} />
            </g>
          );
        })}
        {strike && <Strike key={strike.key} x={strike.x} y={strike.y} color={strikeColor} />}
        {memory === "forget" && <Forgetful />}
        {busy && variant === "ships" && (photo || !isCritterLook(look) ? <PhotoTasks look={look} count={tasks} /> : look === "penguins" ? <Fishes count={tasks} /> : look === "egypt" ? <Scarabs count={tasks} /> : <WorldTasks world={look} color={fill} count={tasks} />)}
      </g>
    </svg>
  );
}

/** Pozycja agenta w stylu „neuro” (Ustawienia, System): siatka neuronowa w barwie agenta, tempo impulsów zależy od obciążenia i zdarzeń. */
export function Octopus(props: ComponentProps<typeof SvgOctopus>) {
  const look = useLook();
  const { resolved } = useTheme();
  const photo = usePhoto();
  if (photo || isCritterLook(look)) return <PenguinAgent {...props} look={look} />;
  if (look === "sea") return <SvgOctopus {...props} />;
  const { color, load, state = "idle", strike, accessory = "none", eyes = "normal", className } = props;
  const energy = state === "aiming" ? 0.7 : state === "hit" ? 0.9 : load === undefined ? 0.14 : 0.14 + Math.max(0, Math.min(1, load)) * 0.6;
  if (look === "drones") return <TowerIcon className={cn("aspect-[17/22]", className)} color={AVATAR_HEX[color]} state={state === "hit" ? "hit" : state === "aiming" ? "aiming" : "idle"} energy={energy} shot={strike?.key ?? 0} />;
  return (
    <NeuralOctopus
      className={cn("pointer-events-none aspect-[17/22] select-none", className)}
      rgb={glowRgb(AVATAR_HEX[color], resolved === "dark" ? 0.4 : 0)}
      energy={energy}
      tone={state === "hit" ? "hit" : "normal"}
      burst={strike?.key ?? 0}
      accessory={accessory}
      eyes={eyes}
    />
  );
}
