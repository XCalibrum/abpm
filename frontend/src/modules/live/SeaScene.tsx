// SPDX-License-Identifier: LicenseRef-ABPM
import { memo, useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { type AvatarColor, type ModelAlias } from "@/modules/agents/agentsApi";
import type { OctopusAccessory, OctopusEyes } from "@/modules/agents/octopusLook";
import { TowerIcon } from "@/shared/drones";
import { Penguin, type PenguinProps } from "@/shared/Penguin";
import { EyeStyle, WornAccessory } from "@/modules/agents/Octopus";
import { useT } from "@/shared/i18n";
import { Camel } from "@/shared/Camel";
import { isCritterLook, useLook, type Look } from "@/shared/look";
import { NeuralOctopus } from "@/shared/NeuralOctopus";
import { type LiveClient, type LiveMessage } from "@/shared/live";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { SeaOctopus } from "./SeaOctopus";
import { drawFront, drawScene, agentColor } from "./scene/draw";
import { glowRgb } from "./scene/neuro";
import { SeaModel, type HorizonAgent, type Octo, type SeaConfig, type SeaCounts } from "./scene/model";

/** Cechy agenta dla ośmiornicy (z konfiguracji agenta). Brak danych to wygląd domyślny. */
export interface AgentTraits {
  skills: number;
  tools: number;
  knowledge: number;
  model: ModelAlias;
  memory: "remember" | "forget";
  /** wygląd wykonawcy agenta (dodatek i oczy z Ustawień) */
  accessory?: OctopusAccessory;
  eyes?: OctopusEyes;
}

export interface SeaSelection {
  kind: "run" | "agent";
  id: string;
}

export interface SeaStats {
  counts: SeaCounts;
  horizon: HorizonAgent[];
}

interface Props {
  client: LiveClient;
  traits?: Record<string, AgentTraits>;
  /** tryb kompaktowy czatu: jedna ośmiornica, tylko statki tej rozmowy */
  conversationId?: string;
  effects?: boolean;
  onSelect?: (s: SeaSelection) => void;
  onStats?: (s: SeaStats) => void;
  className?: string;
}

const COLORS: AvatarColor[] = ["blue", "teal", "green", "amber", "orange", "red", "pink", "violet"];
const DEFAULT_TRAITS: AgentTraits = { skills: 0, tools: 0, knowledge: 0, model: "sonnet", memory: "remember" };

function toSnapshot(client: LiveClient): LiveMessage {
  const s = client.getState();
  return { type: "snapshot", snapshot: { t: "", runs: Object.values(s.runs), slots: s.slots, queued: s.queued, last_hour: s.lastHour } };
}

/** Licznik w rogu sceny, jak w grach. */
interface Hud {
  counts: SeaCounts;
  queue: { name: string; queued: number }[];
}

interface OctoView {
  o: Octo;
  gone: boolean;
}

interface CellProps {
  o: Octo;
  gone: boolean;
  octoW: number;
  w: number;
  h: number;
  dying: boolean;
  slap: boolean;
  traits: AgentTraits;
  labelled: boolean;
  look: Look;
  onPick: (agentId: string) => void;
}

function Critter({ look, ...props }: PenguinProps & { look: Look }) {
  return look === "egypt" ? <Camel {...props} /> : <Penguin {...props} />;
}

/** Jedna ośmiornica w DOM. Przerysowuje się tylko przy zmianie własnego stanu (przy dużym ruchu to ważne). */
const OctoCell = memo(
  function OctoCell({ o, gone, dying, slap, octoW, w, h, traits: tr, labelled, look, onPick }: CellProps) {
    const color = (COLORS.includes(o.avatar.color as AvatarColor) ? o.avatar.color : "blue") as AvatarColor;
    const k = 240 / octoW;
    const strike = o.strike ? { x: o.strike.x * w * k, y: o.strike.y * h * k, key: o.strike.key } : undefined;
    return (
      // scena jest dekoracją `aria-hidden`, a klawiaturowym odpowiednikiem jest dziennik pod sceną
      // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
      <div
        className="absolute cursor-pointer"
        data-testid="sea-octo"
        data-accessory={tr.accessory === "none" ? undefined : tr.accessory}
        data-eyes={tr.eyes === "normal" ? undefined : tr.eyes}
        style={{ left: `${o.x * 100}%`, top: `${o.y * 100}%`, width: octoW, transform: "translate(-50%, -50%)", opacity: gone ? 0 : 1, transition: "opacity 0.5s", zIndex: Math.round(o.y * 100) }}
        onClick={(e) => {
          e.stopPropagation();
          onPick(o.agentId);
        }}
      >
        {look === "drones" ? (
          // lufa celuje w ostatni cel; przegrana wieża gaśnie i się przechyla
          <div style={{ width: octoW * (w < 640 ? 0.6 : 0.8), height: octoW * (w < 640 ? 0.78 : 1.04), marginInline: octoW * (w < 640 ? 0.2 : 0.1) }}>
            <TowerIcon className="h-full w-full" color={agentColor(o.avatar)} state={o.state} dead={dying} shot={o.strike?.key ?? 0} angle={o.aim ? (Math.atan2(o.aim.y * h + octoW * 0.1, o.aim.x * w) * 180) / Math.PI : undefined} />
          </div>
        ) : isCritterLook(look) ? (
          // pingwin stoi na krze (wielbłąd na kamiennym bloku), przegrany się zsuwa
          <div className="relative" style={{ width: octoW * 0.8, marginInline: octoW * 0.1 }}>
            <span className={look === "egypt" ? "absolute inset-x-[2%] bottom-0 h-[12%] rounded-sm bg-[#d9b477] shadow-[0_6px_0_#96693a]" : "absolute inset-x-[-8%] bottom-0 h-[16%] rounded-[50%] bg-[#dceefb] shadow-[0_6px_0_#8fb4d6]"} />
            <div key={o.strike?.key ?? 0} className={o.strike ? "peng-lunge relative" : "relative"} style={{ "--lunge-x": `${(o.strike?.x ?? 0) * w}px`, "--lunge-y": `${(o.strike?.y ?? 0) * h}px`, "--lunge-tilt": (o.strike?.x ?? 0) < 0 ? "-28deg" : "28deg" } as CSSProperties}>
              <Critter look={look} color={agentColor(o.avatar)} mood={dying ? "oops" : o.state === "hit" ? "oops" : o.state === "aiming" ? "busy" : "idle"} viewBox="0 -24 160 202" className={dying ? "relative h-auto w-full translate-y-1/4 opacity-50 transition-all duration-700" : "relative h-auto w-full transition-all"} eyes={<EyeStyle eyes={tr.eyes ?? "normal"} fill="#141b2b" />} hidePupils={tr.eyes === "star"}>
                <WornAccessory kind={tr.accessory ?? "none"} />
              </Critter>
            </div>
          </div>
        ) : look === "neuro" ? (
          <div className={dying ? "opacity-60 transition-opacity duration-700" : undefined} style={{ width: octoW * 1.7, height: octoW * 1.7, marginLeft: -octoW * 0.35, marginTop: -octoW * 0.25, marginBottom: -octoW * 0.45 }}>
            <NeuralOctopus className="h-full w-full" fit={1} oy={0.42} rgb={glowRgb(agentColor(o.avatar))} energy={o.state === "aiming" ? 0.7 : o.state === "hit" ? 0.9 : 0.14} tone={dying ? "dead" : o.state === "hit" ? "hit" : "normal"} burst={o.strike?.key ?? 0} accessory={tr.accessory} eyes={tr.eyes} />
          </div>
        ) : (
          <div className={dying ? undefined : "sea-octo-bob"} style={{ animationDelay: `${(o.slot % 7) * -0.53}s` }}>
            <SeaOctopus color={color} accessory={tr.accessory} eyes={tr.eyes} strike={strike} state={o.state} dying={dying} slap={slap} />
          </div>
        )}
        {labelled && <span className="absolute left-1/2 top-full -mt-2 max-w-[10rem] -translate-x-1/2 truncate rounded bg-black/45 px-1.5 text-[11px] font-medium text-white">{o.name}</span>}
      </div>
    );
  },
  (a, b) => a.gone === b.gone && a.dying === b.dying && a.slap === b.slap && a.octoW === b.octoW && a.w === b.w && a.h === b.h && a.traits === b.traits && a.look === b.look && a.o.agentId === b.o.agentId && a.o.state === b.o.state && a.o.x === b.o.x && a.o.y === b.o.y && a.o.name === b.o.name && a.o.avatar === b.o.avatar && (a.o.strike?.key ?? 0) === (b.o.strike?.key ?? 0) && a.o.aim === b.o.aim,
);

/** Scena Zatoki: warstwa canvas (statki, łucznicy, pociski, fale) i ośmiornice jako elementy DOM w tym samym układzie. */
export function SeaScene({ client, traits, conversationId, effects = true, onSelect, onStats, className }: Props) {
  const t = useT();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const front = useRef<HTMLCanvasElement>(null);
  const [hud, setHud] = useState<Hud | null>(null);
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)", false);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [octos, setOctos] = useState<OctoView[]>([]);
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null);
  const look = useLook();
  const compact = conversationId !== undefined;
  const cols = compact ? 1 : size.w > 0 && size.w < 640 ? 2 : 4;
  const cfg: Partial<SeaConfig> = useMemo(() => ({ cols, reduced, effects, look, ...(compact ? { conversationId, maxOctopi: 1, maxShips: 24 } : {}) }), [cols, reduced, effects, look, compact, conversationId]);
  const model = useMemo(() => new SeaModel(cfg), [cfg]);
  // pętla, rysowanie i klikanie muszą patrzeć na ten sam silnik (nowy po przełączeniu rozmowy)
  const modelRef = useRef(model);
  modelRef.current = model;
  const select = useRef(onSelect);
  select.current = onSelect;
  const stats = useRef(onStats);
  stats.current = onStats;
  const traitsRef = useRef(traits);
  traitsRef.current = traits;

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const octoW = compact ? Math.min(170, Math.max(90, size.h * 0.6)) : Math.min(150, Math.max(84, (size.w / cols) * 0.52));

  // pętla: zdarzenia → model, rysowanie tylko gdy karta widoczna, wolne tempo dla pustej zatoki
  useEffect(() => {
    const cv = canvas.current;
    if (!cv || size.w === 0 || size.h === 0) return;
    const ctx = cv.getContext("2d");
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    cv.width = Math.round(size.w * dpr);
    cv.height = Math.round(size.h * dpr);
    ctx?.setTransform(dpr, 0, 0, dpr, 0, 0);
    const over = front.current;
    const overCtx = over?.getContext("2d");
    if (over) {
      over.width = cv.width;
      over.height = cv.height;
    }
    overCtx?.setTransform(dpr, 0, 0, dpr, 0, 0);
    let hudSignature = "";
    let raf = 0;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let last = performance.now();
    let lastDraw = 0;
    let lastView = 0;
    let signature: string | null = null;
    let dirty = true;
    const visible = () => typeof document === "undefined" || document.visibilityState !== "hidden";
    const m = model;

    const refreshView = (force: boolean) => {
      const nowMs = performance.now();
      if (!force && nowMs - lastView < 250) return;
      lastView = nowMs;
      const list: OctoView[] = [...m.octopi.values()].map((o) => ({ o: { ...o }, gone: false })).concat(m.fading.map((o) => ({ o: { ...o }, gone: true })));
      const sig = list.map((v) => `${v.o.agentId}:${v.gone ? 1 : 0}:${v.o.dying === null ? 0 : 1}:${v.o.slap > 0 ? 1 : 0}:${v.o.state}:${v.o.strike?.key ?? 0}:${v.o.x.toFixed(3)}:${v.o.y.toFixed(3)}:${v.o.aim?.x.toFixed(2)}:${v.o.aim?.y.toFixed(2)}:${v.o.name}`).join("|");
      if (sig !== signature) {
        signature = sig;
        setOctos(list);
      }
      const counts = m.counts();
      const queue = m.queueByAgent().slice(0, 3);
      const next = JSON.stringify([counts, queue]);
      if (next !== hudSignature) {
        hudSignature = next;
        setHud({ counts, queue });
      }
      if (stats.current) stats.current({ counts, horizon: m.horizon() });
    };

    const draw = () => {
      if (!ctx) return;
      drawScene(ctx, m, size.w, size.h, m.now, octoW);
      if (overCtx) drawFront(overCtx, m, size.w, size.h, m.now, octoW);
      dirty = false;
    };

    const frame = (nowMs: number) => {
      raf = requestAnimationFrame(frame);
      const dt = (nowMs - last) / 1000;
      last = nowMs;
      const calm = m.idle && m.horizon().length === 0;
      // pusta zatoka rysuje się rzadziej, ale fale dalej płyną
      if (calm && nowMs - lastDraw < 50) return;
      lastDraw = nowMs;
      m.step(dt);
      draw();
      refreshView(false);
    };

    const staticTick = () => {
      timer = setTimeout(staticTick, 400);
      if (!dirty || !visible()) return;
      m.step(0.1);
      draw();
      refreshView(true);
    };

    const start = () => {
      last = performance.now();
      if (reduced) {
        if (!timer) staticTick();
      } else if (!raf) raf = requestAnimationFrame(frame);
    };
    const stop = () => {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      if (timer) clearTimeout(timer);
      timer = null;
    };
    const resync = () => {
      m.apply(toSnapshot(client));
      dirty = true;
    };

    resync();
    const off = client.subscribe((msg) => {
      if (!visible()) return; // po powrocie karty scena uzgadnia się z migawką
      m.apply(msg);
      dirty = true;
    });
    const onVisibility = () => {
      if (visible()) {
        resync();
        start();
      } else stop();
    };
    document.addEventListener("visibilitychange", onVisibility);
    if (visible()) start();
    refreshView(true);
    return () => {
      stop();
      off();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [client, model, size, reduced, octoW]);

  const pick = useCallback(
    (clientX: number, clientY: number): { kind: "ship" | "far"; id: string } | null => {
      const el = wrap.current;
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const x = (clientX - r.left) / r.width;
      const y = (clientY - r.top) / r.height;
      const m = modelRef.current;
      const pxX = r.width;
      for (const h of m.horizon()) if (Math.hypot((x - h.x) * pxX, (y - h.y) * r.height) < Math.max(14, 22 * h.scale)) return { kind: "far", id: h.agentId };
      for (const s of m.ships.values()) {
        if (!s.near) continue;
        if (Math.hypot((x - s.x) * pxX, (y - s.y) * r.height) < Math.max(18, pxX * 0.03)) return { kind: "ship", id: s.runId };
      }
      return null;
    },
    [],
  );

  const onClick = (e: React.MouseEvent) => {
    const hit = pick(e.clientX, e.clientY);
    if (!hit) return;
    if (hit.kind === "far") modelRef.current.promoteAgent(hit.id);
    else select.current?.({ kind: "run", id: hit.id });
  };

  const onMove = (e: React.PointerEvent) => {
    const hit = pick(e.clientX, e.clientY);
    const el = wrap.current;
    if (!hit || hit.kind !== "far" || !el) {
      if (tip) setTip(null);
      return;
    }
    const info = modelRef.current.agentInfo(hit.id);
    if (!info) return;
    const r = el.getBoundingClientRect();
    setTip({ x: e.clientX - r.left, y: e.clientY - r.top, text: t("live.far_tip", { name: info.name, runs: info.runs, queued: info.queued, errors: info.errors }) });
  };

  return (
    <div
      ref={wrap}
      aria-hidden
      data-testid="sea-scene"
      className={`relative w-full select-none overflow-hidden rounded-lg border border-border ${look === "neuro" ? "bg-[#070b16]" : look === "drones" ? "bg-[#0a121c]" : look === "penguins" ? "bg-[#0a1b36]" : look === "egypt" ? "bg-[#3d2a18]" : "bg-[#0c1e33]"} ${className ?? ""}`}
      onClick={onClick}
      onPointerMove={onMove}
      onPointerLeave={() => setTip(null)}
    >
      <canvas ref={canvas} className="absolute inset-0 h-full w-full" style={{ width: "100%", height: "100%" }} />
      {octos.map(({ o, gone }) => (
        <OctoCell key={`${o.agentId}${gone ? "-out" : ""}`} o={o} gone={gone} dying={o.dying !== null} slap={o.slap > 0} octoW={octoW} w={size.w} h={size.h} traits={traits?.[o.agentId] ?? DEFAULT_TRAITS} labelled={!compact} look={look} onPick={(id) => select.current?.({ kind: "agent", id })} />
      ))}
      <canvas ref={front} className="pointer-events-none absolute inset-0 z-[200] h-full w-full" />
      {!compact && hud && (
        <div className="pointer-events-none absolute right-2 top-2 z-[300] min-w-[11rem] rounded bg-black/60 px-2.5 py-1.5 font-mono text-[11px] leading-5 tabular-nums text-white" data-testid="sea-hud">
          {(
            [
              ["agents", hud.counts.foregroundAgents + hud.counts.horizonAgents],
              ["ships", hud.counts.runs],
              ["queued", hud.counts.queued],
              ["agents_away", hud.counts.horizonAgents],
              ["ships_away", hud.counts.horizonShips],
            ] as const
          ).map(([key, value]) => (
            <div key={key} className="flex justify-between gap-4">
              <span>{t((look === "drones" || isCritterLook(look)) && key !== "queued" ? `live.hud.${look}.${key}` : `live.hud.${key}`)}</span>
              <span className="text-[#7CFC9A]">{value}</span>
            </div>
          ))}
          {hud.queue.length > 0 && (
            <div className="mt-1 border-t border-white/25 pt-1">
              {hud.queue.map((q) => (
                <div key={q.name} className="flex justify-between gap-4 text-white/80">
                  <span className="max-w-[9rem] truncate">{q.name}</span>
                  <span>{q.queued}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      {tip && (
        <div className="pointer-events-none absolute z-[400] max-w-[16rem] rounded bg-black/80 px-2 py-1 text-xs text-white" style={{ left: Math.min(tip.x + 12, Math.max(0, size.w - 260)), top: tip.y + 12 }}>
          {tip.text}
        </div>
      )}
    </div>
  );
}
