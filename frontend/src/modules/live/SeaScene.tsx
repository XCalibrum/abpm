// SPDX-License-Identifier: LicenseRef-ABPM
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Octopus } from "@/modules/agents/Octopus";
import { isAlias, type AvatarColor, type ModelAlias } from "@/modules/agents/agentsApi";
import type { OctopusAccessory, OctopusEyes } from "@/modules/agents/octopusLook";
import { useT } from "@/shared/i18n";
import { type LiveClient, type LiveMessage } from "@/shared/live";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { drawScene } from "./scene/draw";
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
  traits: AgentTraits;
  labelled: boolean;
  onPick: (agentId: string) => void;
}

/** Jedna ośmiornica w DOM. Przerysowuje się tylko przy zmianie własnego stanu (przy dużym ruchu to ważne). */
const OctoCell = memo(
  function OctoCell({ o, gone, octoW, w, h, traits: tr, labelled, onPick }: CellProps) {
    const color = (COLORS.includes(o.avatar.color as AvatarColor) ? o.avatar.color : "blue") as AvatarColor;
    const k = 170 / octoW;
    const strike = o.strike ? { x: o.strike.x * w * k, y: o.strike.y * h * k, key: o.strike.key } : undefined;
    return (
      // scena jest dekoracją `aria-hidden`, a klawiaturowym odpowiednikiem jest dziennik pod sceną
      // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
      <div
        className="absolute cursor-pointer"
        style={{ left: `${o.x * 100}%`, top: `${o.y * 100}%`, width: octoW, transform: "translate(-47%, -41%)", opacity: gone ? 0 : 1, transition: "opacity 0.5s", zIndex: Math.round(o.y * 100) }}
        onClick={(e) => {
          e.stopPropagation();
          onPick(o.agentId);
        }}
      >
        <Octopus color={color} skills={tr.skills} tools={tr.tools} knowledge={tr.knowledge} model={isAlias(tr.model) ? tr.model : "sonnet"} memory={tr.memory} accessory={tr.accessory} eyes={tr.eyes} strike={strike} state={o.state} className="w-full" />
        {labelled && <span className="absolute left-1/2 top-full -mt-5 max-w-[10rem] -translate-x-1/2 truncate rounded bg-black/45 px-1.5 text-[11px] font-medium text-white">{o.name}</span>}
      </div>
    );
  },
  (a, b) => a.gone === b.gone && a.octoW === b.octoW && a.w === b.w && a.h === b.h && a.traits === b.traits && a.o.agentId === b.o.agentId && a.o.state === b.o.state && a.o.x === b.o.x && a.o.y === b.o.y && a.o.name === b.o.name && a.o.avatar === b.o.avatar && (a.o.strike?.key ?? 0) === (b.o.strike?.key ?? 0),
);

/** Scena Zatoki: warstwa canvas (statki, łucznicy, pociski, fale) i ośmiornice jako elementy DOM w tym samym układzie. */
export function SeaScene({ client, traits, conversationId, effects = true, onSelect, onStats, className }: Props) {
  const t = useT();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)", false);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [octos, setOctos] = useState<OctoView[]>([]);
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null);
  const compact = conversationId !== undefined;
  const cols = compact ? 1 : size.w > 0 && size.w < 640 ? 2 : 4;
  const cfg: Partial<SeaConfig> = useMemo(() => ({ cols, reduced, effects, ...(compact ? { conversationId, maxOctopi: 1, maxShips: 24 } : {}) }), [cols, reduced, effects, compact, conversationId]);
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

  const labels = useMemo(
    () => ({
      agentsAway: (n: number) => t("live.away_agents", { n }),
      shipsAway: (n: number) => t("live.away_ships", { n }),
      queue: (n: number) => t("live.anchorage", { n }),
    }),
    [t],
  );

  // pętla: zdarzenia → model, rysowanie tylko gdy karta widoczna, wolne tempo dla pustej zatoki
  useEffect(() => {
    const cv = canvas.current;
    if (!cv || size.w === 0 || size.h === 0) return;
    const ctx = cv.getContext("2d");
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    cv.width = Math.round(size.w * dpr);
    cv.height = Math.round(size.h * dpr);
    ctx?.setTransform(dpr, 0, 0, dpr, 0, 0);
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
      const sig = list.map((v) => `${v.o.agentId}:${v.gone ? 1 : 0}:${v.o.state}:${v.o.strike?.key ?? 0}:${v.o.x.toFixed(3)}:${v.o.y.toFixed(3)}:${v.o.name}`).join("|");
      if (sig !== signature) {
        signature = sig;
        setOctos(list);
      }
      if (stats.current) stats.current({ counts: m.counts(), horizon: m.horizon() });
    };

    const draw = () => {
      if (!ctx) return;
      drawScene(ctx, m, size.w, size.h, labels, m.now);
      dirty = false;
    };

    const frame = (nowMs: number) => {
      raf = requestAnimationFrame(frame);
      const dt = (nowMs - last) / 1000;
      last = nowMs;
      const calm = m.idle && m.horizon().length === 0;
      if (calm && nowMs - lastDraw < 200) return;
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
  }, [client, model, size, reduced, labels]);

  const octoW = compact ? Math.min(150, Math.max(70, size.h * 0.42)) : Math.min(150, Math.max(64, (size.w / cols) * 0.42));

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
      className={`relative w-full select-none overflow-hidden rounded-lg border border-border bg-[#17608f] ${className ?? ""}`}
      onClick={onClick}
      onPointerMove={onMove}
      onPointerLeave={() => setTip(null)}
    >
      <canvas ref={canvas} className="absolute inset-0 h-full w-full" style={{ width: "100%", height: "100%" }} />
      {octos.map(({ o, gone }) => (
        <OctoCell key={`${o.agentId}${gone ? "-out" : ""}`} o={o} gone={gone} octoW={octoW} w={size.w} h={size.h} traits={traits?.[o.agentId] ?? DEFAULT_TRAITS} labelled={!compact} onPick={(id) => select.current?.({ kind: "agent", id })} />
      ))}
      {tip && (
        <div className="pointer-events-none absolute z-50 max-w-[16rem] rounded bg-black/80 px-2 py-1 text-xs text-white" style={{ left: Math.min(tip.x + 12, Math.max(0, size.w - 260)), top: tip.y + 12 }}>
          {tip.text}
        </div>
      )}
    </div>
  );
}
