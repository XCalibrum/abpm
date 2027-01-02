// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Bitwa w trybie fotorealistycznym: „stanowisko i tor”. Agent stoi po lewej, jego zadania płyną torem od prawej:
 * najbliżej te w toku (kulki to wywołania narzędzi), dalej kolejka. Udane agent łapie, nieudane opada na czerwono.
 * W Zatoce każdy agent ma własną kartę, w czacie jest jeden tor na całą szerokość. Stan liczy ten sam silnik co
 * rysunkowa scena (`SeaModel`), ruch robią przejścia CSS.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { isCritterLook, photoUrl, useLook } from "@/shared/look";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { useTheme } from "@/shared/theme";
import { agentColor } from "./scene/draw";
import { SeaModel, type SeaConfig } from "./scene/model";
import { toSnapshot, type Props } from "./SeaScene";

const TICK_MS = 120;
const LANE_MAX = { compact: 9, card: 5 };

interface Task {
  runId: string;
  phase: "queued" | "active" | "caught" | "lost";
  small: boolean;
  calls: number;
}

interface Station {
  agentId: string;
  name: string;
  color: string;
  tasks: Task[];
  errors: number;
  gone: boolean;
}

interface View {
  stations: Station[];
  away: { agentId: string; name: string; ships: number }[];
  counts: ReturnType<SeaModel["counts"]>;
}

const ORDER = { caught: 0, lost: 0, active: 1, queued: 2 };

function viewOf(m: SeaModel): View {
  const calls = new Map<string, number>();
  for (const p of m.projectiles) if (p.kind === "ball") calls.set(p.runId, (calls.get(p.runId) ?? 0) + 1);
  const station = (o: { agentId: string; name: string; avatar: Parameters<typeof agentColor>[0] }, gone: boolean): Station => ({
    agentId: o.agentId,
    name: o.name,
    color: agentColor(o.avatar),
    gone,
    errors: m.agentInfo(o.agentId)?.errors ?? 0,
    tasks: [...m.ships.values()]
      .filter((s) => s.agentId === o.agentId)
      .sort((p, q) => p.bornAt - q.bornAt)
      .map((s): Task => ({
        runId: s.runId,
        small: s.small,
        calls: Math.min(3, calls.get(s.runId) ?? 0),
        phase: s.phase === "queued" ? "queued" : s.phase === "eaten" || s.phase === "strike" || s.phase === "toss" ? "caught" : s.phase === "leave" || s.phase === "burn" || s.phase === "sink" ? "lost" : "active",
      }))
      .sort((p, q) => ORDER[p.phase] - ORDER[q.phase]),
  });
  return {
    stations: [...m.octopi.values()].map((o) => station(o, false)),
    away: m.horizon().map((h) => ({ agentId: h.agentId, name: h.name, ships: h.ships })),
    counts: m.counts(),
  };
}

function Lane({ station, compact, onPick }: { station: Station; compact: boolean; onPick: (runId: string) => void }) {
  const look = useLook();
  const max = compact ? LANE_MAX.compact : LANE_MAX.card;
  const shown = station.tasks.slice(0, max);
  const rest = station.tasks.length - shown.length;
  const slot = 100 / (max + 0.6);
  return (
    <div className="relative h-full min-w-0 flex-1">
      {/* tor: delikatna linia, po której płyną zadania */}
      <div className="absolute inset-x-1 top-[62%] h-px bg-gradient-to-r from-white/60 via-white/25 to-transparent" />
      {shown.map((task, i) => (
        <button
          key={task.runId}
          type="button"
          tabIndex={-1}
          data-testid="photo-task"
          data-phase={task.phase}
          onClick={(e) => {
            e.stopPropagation();
            onPick(task.runId);
          }}
          className="photo-task absolute flex flex-col items-center"
          style={{
            width: `${slot}%`,
            left: task.phase === "caught" ? "-14%" : `${i * slot}%`,
            top: task.phase === "lost" ? "72%" : compact ? "34%" : "30%",
            opacity: task.phase === "queued" ? 0.5 : task.phase === "caught" || task.phase === "lost" ? 0 : 1,
            transform: `scale(${task.phase === "caught" ? 0.35 : task.small ? 0.72 : task.phase === "queued" ? 0.82 : 1})`,
          }}
        >
          <span className="flex h-3 items-center gap-0.5">
            {Array.from({ length: task.calls }, (_, k) => (
              <span key={k} className="photo-call h-1.5 w-1.5 rounded-full bg-white shadow-[0_0_6px_#fff]" style={{ animationDelay: `${k * 0.18}s` }} />
            ))}
          </span>
          <img
            src={photoUrl("task", look)}
            alt=""
            draggable={false}
            className={cn("h-auto max-h-12 w-[125%] max-w-24 -scale-x-100 object-contain drop-shadow-[0_6px_6px_rgba(0,0,0,0.45)]", task.phase === "active" && "photo-swim")}
            style={task.phase === "lost" ? { filter: "sepia(1) saturate(6) hue-rotate(-45deg)" } : undefined}
          />
          <span className="mt-0.5 h-1 w-6 rounded-full" style={{ background: station.color }} />
        </button>
      ))}
      {rest > 0 && <span className="absolute bottom-1 right-1 rounded-full bg-black/55 px-2 text-[11px] font-semibold text-white">+{rest}</span>}
    </div>
  );
}

function Figure({ station, className }: { station: Station; className: string }) {
  const look = useLook();
  const pose = station.tasks.some((t) => t.phase === "caught") ? "happy" : station.tasks.some((t) => t.phase === "lost") ? "shy" : "idle";
  return (
    <div className={cn("relative shrink-0", className)}>
      <img
        src={photoUrl(pose, look)}
        alt=""
        draggable={false}
        className={cn("h-full w-full object-contain object-bottom drop-shadow-[0_8px_8px_rgba(0,0,0,0.5)]", station.tasks.some((t) => t.phase === "active") && "photo-breathe")}
      />
      <span className="absolute bottom-0 left-1/2 h-1.5 w-1/2 -translate-x-1/2 rounded-full" style={{ background: station.color }} />
    </div>
  );
}

export function PhotoStage({ client, conversationId, onSelect, onStats, className }: Props) {
  const t = useT();
  const look = useLook();
  const { resolved } = useTheme();
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)", false);
  const compact = conversationId !== undefined;
  const cfg: Partial<SeaConfig> = useMemo(() => ({ reduced, look, effects: true, ...(compact ? { conversationId, maxOctopi: 1, maxShips: 24 } : {}) }), [reduced, look, compact, conversationId]);
  const model = useMemo(() => new SeaModel(cfg), [cfg]);
  const [view, setView] = useState<View>(() => viewOf(model));
  const stats = useRef(onStats);
  stats.current = onStats;

  useEffect(() => {
    let signature = "";
    let last = performance.now();
    const refresh = () => {
      const next = viewOf(model);
      const sig = JSON.stringify(next);
      if (sig === signature) return;
      signature = sig;
      setView(next);
      stats.current?.({ counts: next.counts, horizon: model.horizon() });
    };
    const resync = () => {
      model.apply(toSnapshot(client));
      refresh();
    };
    resync();
    const off = client.subscribe((msg) => model.apply(msg));
    const timer = setInterval(() => {
      const now = performance.now();
      model.step(Math.min(1, (now - last) / 1000));
      last = now;
      if (document.visibilityState !== "hidden") refresh();
    }, TICK_MS);
    return () => {
      clearInterval(timer);
      off();
    };
  }, [client, model]);

  const pickRun = (id: string) => onSelect?.({ kind: "run", id });
  const pickAgent = (id: string) => onSelect?.({ kind: "agent", id });
  const background = photoUrl(compact || resolved === "dark" ? "bay" : "day", look);
  const solo = view.stations[0];
  const hud = (key: string) => t(look === "drones" || isCritterLook(look) ? `live.hud.${look}.${key}` : `live.hud.${key}`);

  return (
    <div aria-hidden data-testid="sea-scene" data-photo="" className={cn("relative w-full select-none overflow-hidden rounded-lg border border-border bg-[#0c1e33]", className)}>
      <img src={background} alt="" className="absolute inset-0 h-full w-full object-cover object-top" />
      <div className="absolute inset-0 bg-gradient-to-t from-black/55 via-black/10 to-black/10" />
      {compact ? (
        solo && (
          // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
          <div data-testid="sea-octo" className="absolute inset-0 flex items-stretch gap-2 px-3 py-1.5" onClick={() => pickAgent(solo.agentId)}>
            <Figure station={solo} className="h-full w-24" />
            <Lane station={solo} compact onPick={pickRun} />
          </div>
        )
      ) : (
        <>
          <div className="absolute inset-0 overflow-y-auto overflow-x-hidden p-3 pt-14">
            <div className="grid grid-cols-[repeat(auto-fill,minmax(min(25rem,100%),1fr))] gap-3">
              {view.stations.map((s) => (
                // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
                <div key={s.agentId} data-testid="sea-octo" onClick={() => pickAgent(s.agentId)} className="cursor-pointer rounded-xl border border-white/20 bg-slate-950/35 p-2 text-white shadow-lg backdrop-blur-md transition-colors hover:border-white/50">
                  <div className="flex items-center justify-between gap-2 px-1 text-xs">
                    <span className="truncate text-sm font-semibold">{s.name}</span>
                    <span className="flex shrink-0 gap-2 tabular-nums">
                      <span>▶ {s.tasks.filter((x) => x.phase === "active").length}</span>
                      <span className="text-white/60">⏳ {s.tasks.filter((x) => x.phase === "queued").length}</span>
                      {s.errors > 0 && <span className="text-red-300">✕ {s.errors}</span>}
                    </span>
                  </div>
                  <div className="flex h-24 items-stretch gap-1">
                    <Figure station={s} className="h-full w-20" />
                    <Lane station={s} compact={false} onPick={pickRun} />
                  </div>
                </div>
              ))}
            </div>
            {view.away.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {view.away.map((a) => (
                  <button key={a.agentId} type="button" tabIndex={-1} onClick={() => model.promoteAgent(a.agentId)} className="rounded-full bg-slate-950/55 px-3 py-1 text-xs text-white backdrop-blur">
                    {a.name} · {a.ships}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div data-testid="sea-hud" className="absolute right-3 top-3 flex gap-3 rounded-full bg-slate-950/55 px-4 py-1.5 text-xs tabular-nums text-white backdrop-blur">
            <span>
              {hud("agents")} <b>{view.counts.foregroundAgents + view.counts.horizonAgents}</b>
            </span>
            <span>
              {hud("ships")} <b>{view.counts.runs}</b>
            </span>
            <span>
              {t("live.hud.queued")} <b>{view.counts.queued}</b>
            </span>
          </div>
        </>
      )}
    </div>
  );
}
