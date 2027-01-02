// SPDX-License-Identifier: LicenseRef-ABPM
import { stepTime, type CanvasTiming } from "./canvasTiming";
import { Background, BackgroundVariant, MiniMap, Panel, ReactFlow, ReactFlowProvider, useReactFlow, useStore } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { AlertTriangle, ChevronDown, ChevronUp, ChevronsLeft, ChevronsLeftRight, ChevronsRight, Eye, EyeOff, Maximize, Minus, OctagonAlert, Plus, ShieldCheck, X } from "lucide-react";
import { ConfirmDialog } from "@/modules/design_system";
import { useEffect, useId, useMemo, useRef, useState, type CSSProperties } from "react";
import { useSubprocessStarts } from "./subprocessStart";
import { collapsedOf, collapseGroups, GROUP_ZOOM, useGroups } from "./grouping";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { canvasPhoto, photoUrl, useCanvasDirection, useCanvasStyle } from "@/shared/look";
import { PHOTO_READY } from "@/shared/photoMeta";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { useTheme } from "@/shared/theme";
import "./canvas.css";
import "./canvasStyles.css";
import { CANVAS_THEMES } from "./canvasThemes";
import { CanvasScrollbars } from "./CanvasScrollbars";
import { useFoldedPools } from "./useFoldedPools";
import { computeLayout, type InsertPoint } from "./layout";
import { foldLoops, loopSizes } from "./loops";
import { BRANCH_COLORS, CanvasContext, DragLayer, KIND_ICONS, KIND_STRIP, KIND_TEXT, LoopNode, PoolNode, StartNode, StepNode, WiresNode, type CanvasApi, type LoopCanvasNode, type PoolCanvasNode, type StartCanvasNode, type StepCanvasNode, type Wire, type WiresCanvasNode } from "./nodes";
import { errorRoots } from "./muting";
import { describeRule } from "./sourceExpr";
import { DIM_MAX, DIM_MIN, useMuted, type MutedView } from "./useMuted";
import { dragStore, edgePanDelta, useDragState, type DragPayload } from "./pointerDnd";
import { branches, connectSteps, detachStep, fits, insertStep, isSystemKind, moveStep, moveToPool, poolFor, removeEdge, removePool, sameSpot, STEP_KINDS, SYSTEM_KINDS, SYSTEM_POOL, triggerOf, type Issue, type PoolOut, type ProcessSpec, type Slot, type LinkMode, type StepKind } from "./processApi";
import { syncJoins } from "./joins";
import { LinesNode, pillSpot, type LineHandlers, type LinesCanvasNode } from "./CheckpointLines";
import type { LineState } from "./checkpoints";
import { viewMapping } from "./checkpointView";
import { useLineEditing } from "./useLineEditing";

/** Miejsce nad poolem na jego przyciski, które pokazują się po najechaniu. */
const TOOLS_ROOM = 44;

const nodeTypes = { pool: PoolNode, step: StepNode, start: StartNode, wires: WiresNode, loop: LoopNode, lines: LinesNode };
const KINDS = STEP_KINDS;
/** Neutral: załamania przewodów pod kątem prostym. */
const sharpen = (path: string) => path.replace(/L [-\d.]+ [-\d.]+ Q ([-\d.]+ [-\d.]+) ([-\d.]+ [-\d.]+)/g, "L $1 L $2");
const LINK_COLORS: Record<LinkMode, string> = { next: "rgb(var(--accent))", rework: "rgb(var(--reject))", error: "rgb(var(--danger))" };

type CanvasNode = PoolCanvasNode | LoopCanvasNode | StepCanvasNode | StartCanvasNode | WiresCanvasNode | LinesCanvasNode;
/** Uwagi dotyczące startu procesu — pokazywane na bloczku startowym. */
const isStartIssue = (i: Issue) => i.path === "start" || i.path.startsWith("trigger");

interface Props {
  /** klucz zapamiętanych wygaszonych ścieżek (pamięć przeglądarki) */
  processId: string;
  spec: ProcessSpec;
  pools: PoolOut[];
  issues: Issue[];
  onChange: (spec: ProcessSpec) => void;
  onOpenStep: (id: string) => void;
  onOpenPool: (id: string) => void;
  onOpenAgent?: (agentId: string) => void;
  onOpenStart: () => void;
  /** ustawienia punktu kontrolnego (klik w linię) */
  onOpenCheckpoint?: (id: string) => void;
  /** stany linii punktów kontrolnych w podglądzie przebiegu */
  marks?: Readonly<Record<string, LineState>>;
  /** czasy kroków i modele pul w podglądzie przebiegu */
  timing?: CanvasTiming;
  /** podgląd wersji: bez palety, „+”, przeciągania i usuwania */
  readOnly?: boolean;
  /** chwilowa blokada (agent pracuje): paleta zostaje na miejscu, żeby schemat nie zmieniał szerokości */
  busy?: boolean;
  /** wybór źródła wartości: klikalne tylko kroki poprzedzające, reszta wygaszona, edytowany i wybrany krok wyróżnione */
  pick?: { selectable: ReadonlySet<string>; current: string; selected?: string | null };
  /** podgląd przebiegu: kroki i przewody, którymi przeszedł przebieg do bieżącego miejsca, reszta wygaszona (bez ręcznego wygaszania) */
  trail?: { steps: ReadonlySet<string>; edges: ReadonlySet<string>; current: string | null; /** kroki trwające jednocześnie (gałęzie) */ active?: ReadonlySet<string>; /** przewody, którymi biegnie smuga wybranej chwili */ flight?: ReadonlySet<string> };
  /** kroki zmienione przez agenta z czatu: wyróżnione na schemacie */
  changed?: ReadonlySet<string>;
  /** czat z agentem otwarty: widok sam pokazuje zmienione kroki (bez zmian cały proces) */
  follow?: boolean;
  /** wysokość kanwy (domyślnie prawie cały ekran) */
  heightClass?: string;
  /** dopasuj widok do ekranu przy każdej zmianie rozmiaru kanwy (np. przesuwanie podziału kolumn) */
  fitOnResize?: boolean;
  /** mały przykład (Ustawienia): cały proces w oknie, bez mapki, przycisków widoku i przewijania */
  preview?: boolean;
}

const PALETTE_KEY = "abpm.palette.collapsed";
const readCollapsed = () => {
  try {
    return window.localStorage.getItem(PALETTE_KEY) === "1";
  } catch {
    return false;
  }
};

/** Paleta rodzajów kroków: przeciągnij na „+” albo kliknij (dopisuje na końcu procesu). Zwijana do samych ikon. */
function Palette({ spec, onAdd, focusKinds, onFocus, onAddLine, onPressLine }: { spec: ProcessSpec; onAdd: (k: StepKind) => void; focusKinds: StepKind[]; onFocus: (k: StepKind) => void; onAddLine: () => void; onPressLine: (e: React.PointerEvent) => void }) {
  const t = useT();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const toggle = () => {
    setCollapsed(!collapsed);
    try {
      window.localStorage.setItem(PALETTE_KEY, collapsed ? "0" : "1");
    } catch {
      /* zapamiętanie stanu jest tylko wygodą */
    }
  };
  return (
    <aside aria-label={t("process.palette")} className={cn("flex shrink-0 flex-col gap-1.5 overflow-y-auto overflow-x-hidden border-r border-border bg-surface p-2 transition-[width] duration-150 motion-reduce:transition-none", collapsed ? "w-14" : "w-60")}>
      <button
        type="button"
        onClick={toggle}
        aria-expanded={!collapsed}
        aria-label={collapsed ? t("process.palette.expand") : t("process.palette.collapse")}
        title={collapsed ? t("process.palette.expand") : t("process.palette.collapse")}
        className={cn("flex items-center gap-2 rounded-md px-2 py-1 text-xs font-semibold uppercase tracking-wide text-muted hover:text-text", collapsed ? "justify-center" : "justify-between")}
      >
        {!collapsed && <span>{t("process.palette")}</span>}
        {collapsed ? <ChevronsRight size={16} aria-hidden /> : <ChevronsLeft size={16} aria-hidden />}
      </button>
      {KINDS.map((kind) => {
        const Icon = KIND_ICONS[kind];
        const possible = spec.pools.length > 0;
        // oko: widać kroki zaznaczonych rodzajów (gdy proces ma takie kroki), kolejne kliknięcia dokładają rodzaje
        const present = spec.steps.some((s) => s.kind === kind);
        const on = focusKinds.includes(kind);
        const eyeKey = on ? (focusKinds.length === 1 ? "process.focus.off" : "process.focus.remove") : focusKinds.length ? "process.focus.add" : "process.focus.on";
        const eyeLabel = t(eyeKey, { kind: t(`process.kind.${kind}`) });
        return (
          <div key={kind} className="group/kind relative">
          <button
            type="button"
            disabled={!possible}
            aria-label={t("process.palette.add", { kind: t(`process.kind.${kind}`) })}
            title={collapsed ? t(`process.kind.${kind}`) : t("process.palette.hint")}
            onClick={() => onAdd(kind)}
            onPointerDown={(e) => possible && dragStore.arm(e, { kind: "palette", step: kind, label: t(`process.kind.${kind}`) })}
            style={{ touchAction: "none" }}
            className={cn(
              "relative flex w-full select-none items-center gap-2 overflow-hidden rounded-lg border bg-gradient-to-b from-raised to-surface py-2 text-left text-sm transition-[transform,box-shadow,border-color] duration-150 hover:-translate-y-0.5 hover:border-accent hover:shadow-glow disabled:cursor-not-allowed disabled:opacity-40 enabled:cursor-grab enabled:active:cursor-grabbing motion-reduce:transition-none motion-reduce:hover:translate-y-0",
              collapsed ? "justify-center px-0" : "pl-3.5 pr-9",
              on ? "border-accent" : "border-field",
            )}
          >
            <span aria-hidden data-strip="" className={cn("absolute inset-y-0 left-0 w-1", KIND_STRIP[kind])} />
            <Icon size={16} aria-hidden className={cn("shrink-0", KIND_TEXT[kind])} />
            {!collapsed && (
              <span className="min-w-0">
                <span className="block font-medium">{t(`process.kind.${kind}`)}</span>
                <span className="block text-[10px] leading-tight text-muted">{t(`process.palette.who.${kind}`)}</span>
              </span>
            )}
          </button>
          {!collapsed && present && (
            <button
              type="button"
              aria-label={eyeLabel}
              title={eyeLabel}
              aria-pressed={on}
              onClick={() => onFocus(kind)}
              className={cn(
                "absolute right-1.5 top-1/2 grid h-7 w-7 -translate-y-1/2 place-items-center rounded-md transition-opacity hover:bg-accent/10 hover:text-accent focus-visible:opacity-100 group-hover/kind:opacity-100 motion-reduce:transition-none",
                on ? "text-accent opacity-100" : "text-muted opacity-0",
              )}
            >
              {on ? <EyeOff size={15} aria-hidden /> : <Eye size={15} aria-hidden />}
            </button>
          )}
          </div>
        );
      })}
      <div className="mt-1 border-t border-border pt-2">
        <button
          type="button"
          disabled={spec.steps.length < 2}
          aria-label={t("checkpoint.add")}
          title={collapsed ? t("checkpoint.name") : t("checkpoint.add_hint")}
          onClick={onAddLine}
          onPointerDown={spec.steps.length < 2 ? undefined : onPressLine}
          style={{ touchAction: "none" }}
          className={cn("relative flex w-full select-none items-center gap-2 overflow-hidden rounded-lg border border-dashed border-[rgb(var(--lvl2)/0.7)] bg-[rgb(var(--lvl2)/0.05)] py-2 text-left text-sm transition-[transform,box-shadow,border-color] duration-150 hover:-translate-y-0.5 hover:border-[rgb(var(--lvl2))] hover:shadow-glow disabled:cursor-not-allowed disabled:opacity-40 enabled:cursor-grab enabled:active:cursor-grabbing motion-reduce:transition-none motion-reduce:hover:translate-y-0", collapsed ? "justify-center px-0" : "pl-3.5 pr-2")}
        >
          <ShieldCheck size={16} aria-hidden className="shrink-0 text-[rgb(var(--lvl2))]" />
          {!collapsed && (
            <span className="min-w-0">
              <span className="block font-medium">{t("checkpoint.name")}</span>
              <span className="block text-[10px] leading-tight text-muted">{t("checkpoint.who")}</span>
            </span>
          )}
        </button>
      </div>
    </aside>
  );
}

function ViewControls({ spec, view, focused, onClearFocus, onNotice, onUnfoldAll }: { spec: ProcessSpec; view: MutedView; focused: boolean; onClearFocus: () => void; onNotice: (text: string) => void; onUnfoldAll?: () => void }) {
  const t = useT();
  const rf = useReactFlow();
  const anyMuted = view.muted.edges.size > 0 || focused;
  const errors = errorRoots(spec);
  const button = "flex h-8 w-8 items-center justify-center rounded-md border border-field bg-surface text-text transition-colors hover:border-accent hover:text-accent";
  return (
    <Panel position="bottom-left">
      <div role="toolbar" aria-label={t("process.view")} className="flex flex-col gap-1">
        <button type="button" className={button} aria-label={t("process.zoom_in")} title={t("process.zoom_in")} onClick={() => void rf.zoomIn({ duration: 200 })}>
          <Plus size={16} aria-hidden />
        </button>
        <button type="button" className={button} aria-label={t("process.zoom_out")} title={t("process.zoom_out")} onClick={() => void rf.zoomOut({ duration: 200 })}>
          <Minus size={16} aria-hidden />
        </button>
        <button type="button" className={button} aria-label={t("process.fit")} title={t("process.fit")} onClick={() => void rf.fitView({ padding: 0.12, maxZoom: 1, duration: 200 })}>
          <Maximize size={16} aria-hidden />
        </button>
        {onUnfoldAll && (
          <button type="button" className={button} aria-label={t("process.pool.unfold_all")} title={t("process.pool.unfold_all")}
            onClick={() => {
              onUnfoldAll();
              // po przeliczeniu układu cały proces w widoku, żeby rozwinięte poole były od razu widać
              setTimeout(() => void rf.fitView({ padding: 0.12, maxZoom: 1, duration: 200 }), 50);
            }}
          >
            <ChevronsLeftRight size={16} aria-hidden />
          </button>
        )}
        {errors.length > 0 && !errors.every((id) => view.muted.edges.has(id)) && (
          <button
            type="button"
            className={cn(button, "mt-2")}
            aria-label={t("process.mute.errors")}
            title={t("process.mute.errors")}
            onClick={() => {
              view.setRoots([...new Set([...view.roots, ...errors])]);
              onNotice(t("process.mute.errors_done"));
            }}
          >
            <OctagonAlert size={16} aria-hidden />
          </button>
        )}
        {anyMuted && (
          <div role="group" aria-label={t("process.mute.group")} className="mt-2 flex flex-col items-center gap-1">
            <input
              type="range"
              min={DIM_MIN}
              max={DIM_MAX}
              step={0.05}
              value={view.dimLevel}
              onChange={(e) => view.setDimLevel(Number(e.target.value))}
              aria-label={t("process.mute.level")}
              aria-valuetext={`${Math.round(view.dimLevel * 100)}%`}
              title={t("process.mute.level")}
              className="nopan h-24 w-8 cursor-pointer accent-[rgb(var(--accent))]"
              style={{ writingMode: "vertical-lr", direction: "rtl" }}
            />
            <button
              type="button"
              className={button}
              aria-label={t("process.mute.show_all")}
              title={t("process.mute.show_all")}
              onClick={() => {
                view.setRoots([]);
                onClearFocus();
                onNotice(t("process.mute.shown_all"));
              }}
            >
              <Eye size={16} aria-hidden />
            </button>
          </div>
        )}
      </div>
    </Panel>
  );
}

/** Uwagi blokujące uruchomienie — zwijana lista w rogu kanwy; uwaga kroku/poola otwiera jego ustawienia. */
function IssuesPanel({ issues, onOpenStep, onOpenPool, onOpenStart }: { issues: Issue[]; onOpenStep: (id: string) => void; onOpenPool: (id: string) => void; onOpenStart: () => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  if (!issues.length) return null;
  return (
    <Panel position="bottom-center" className="!mb-3 max-w-[calc(100%-1rem)]">
      <section aria-label={t("process.issues")} className={cn("flex flex-col-reverse rounded-lg border border-danger/40 bg-surface/95 shadow-glow", open && "w-80 max-w-full")}>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm font-semibold">
          <AlertTriangle size={15} className="shrink-0 text-danger" aria-hidden />
          <span className="flex-1">{t("process.issue_count", { count: issues.length })}</span>
          {open ? <ChevronDown size={15} aria-hidden /> : <ChevronUp size={15} aria-hidden />}
        </button>
        {open && (
          <ul className="max-h-64 space-y-0.5 overflow-y-auto overflow-x-hidden border-b border-border p-1.5 text-xs">
            {issues.map((i, n) => {
              const go = i.params.step ? () => onOpenStep(i.params.step as string) : i.params.pool ? () => onOpenPool(i.params.pool as string) : i.path.startsWith("trigger") ? onOpenStart : null;
              return (
                <li key={n}>
                  {go ? (
                    <button type="button" onClick={go} className="w-full rounded px-1.5 py-1 text-left hover:bg-raised hover:text-accent">
                      {i.message}
                    </button>
                  ) : (
                    <p className="px-1.5 py-1">{i.message}</p>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </Panel>
  );
}

/** Menu „+”: rodzaje kroków pogrupowane wg poola (tylko pasujące do miejsca). */
function KindMenu({ spec, point, poolName, onPick, onClose }: { spec: ProcessSpec; point: InsertPoint; poolName: (id: string) => string; onPick: (slot: Slot, kind: StepKind) => void; onClose: () => void }) {
  const t = useT();
  const first = useRef<HTMLButtonElement>(null);
  useEffect(() => first.current?.focus(), []);
  let n = 0;
  return (
    <div role="menu" aria-label={t("process.plus.menu")} className="max-h-80 w-56 overflow-y-auto overflow-x-hidden rounded-lg border border-border bg-surface p-1 shadow-glow motion-safe:animate-fade-in">
      <div className="flex items-center justify-between px-2 py-1">
        <span className="text-xs font-semibold text-muted">{t("process.plus.menu")}</span>
        <button type="button" aria-label={t("common.cancel")} onClick={onClose} className="rounded p-0.5 text-muted hover:text-text">
          <X size={13} aria-hidden />
        </button>
      </div>
      {[...spec.pools.filter((p) => !p.system).map((p) => ({ id: p.id, kinds: KINDS.filter((k) => !isSystemKind(k) || k === "manual") })), { id: SYSTEM_POOL, kinds: [...SYSTEM_KINDS.filter((k) => k !== "loop_end" && k !== "fork" && k !== "join"), "gate" as StepKind] }].map((pool) => (
        <div key={pool.id} className="border-t border-border py-1">
          <p className="truncate px-2 text-[11px] font-semibold uppercase tracking-wide text-muted">{poolName(pool.id)}</p>
          {pool.kinds
            .filter((k) => fits(k, point))
            .map((kind) => {
              const Icon = KIND_ICONS[kind];
              const ref = n++ === 0 ? first : undefined;
              return (
                <button
                  key={kind}
                  ref={ref}
                  type="button"
                  role="menuitem"
                  aria-label={t("process.plus.item", { kind: t(`process.kind.${kind}`), pool: poolName(pool.id) })}
                  onClick={() => onPick({ ...point, pool: pool.id, assistant: kind === "manual" && pool.id !== SYSTEM_POOL }, kind)}
                  className="flex w-full items-center gap-2 rounded px-2 py-1 text-left text-sm hover:bg-raised hover:text-accent focus-visible:bg-raised"
                >
                  <Icon size={14} aria-hidden className="shrink-0 text-accent" />
                  {t(`process.kind.${kind}`)}
                </button>
              );
            })}
        </div>
      ))}
    </div>
  );
}

function Canvas({ processId, spec, pools, issues, onChange, onOpenStep, onOpenPool, onOpenAgent, onOpenStart, readOnly = false, pick, trail, changed, follow = false, heightClass, fitOnResize = false, busy = false, onOpenCheckpoint, marks, timing, preview = false }: Props) {
  const t = useT();
  const { resolved } = useTheme();
  const style = useCanvasStyle();
  const photo = canvasPhoto.use() && PHOTO_READY.canvas.includes(style);
  const horizontal = useCanvasDirection() === "horizontal";
  // neurolink, lawa i woda są zawsze ciemne, ziemia zawsze jasna, niezależnie od motywu aplikacji
  const theme = CANVAS_THEMES[style].scheme ?? resolved;
  const wide = useMediaQuery("(min-width: 1024px)");
  const [picked, setPicked] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  // ostatnie usunięcie z kanwy — „Cofnij” przywraca definicję sprzed usunięcia
  const [undo, setUndo] = useState<{ spec: ProcessSpec; name: string; message?: string } | null>(null);
  useEffect(() => {
    if (!undo) return;
    const timer = window.setTimeout(() => setUndo(null), 8000);
    return () => window.clearTimeout(timer);
  }, [undo]);
  const box = useRef<HTMLDivElement>(null);
  const boxId = useId();
  // grupy jednakowych kroków: tylko widok (definicja bez zmian), od progu powiększenia rozwijają się same
  const grouping = useGroups(processId, spec);
  const autoOpen = useStore((s) => s.transform[2] >= GROUP_ZOOM);
  const collapsed = useMemo(() => collapsedOf(grouping.groups, grouping.manual, autoOpen), [grouping.groups, grouping.manual, autoOpen]);
  const fold = useFoldedPools(processId, spec.pools.map((p) => p.id));
  // zwinięte pętle: stan widoku jak zwinięte pule (środek pętli znika ze schematu)
  const loopFold = useFoldedPools(processId, spec.steps.filter((s) => s.kind === "loop").map((s) => s.id), "loops");
  const mapping = useMemo(() => viewMapping(spec, collapsed, loopFold.folded), [spec, collapsed, loopFold.folded]);
  const view = useMemo(() => {
    const shown = foldLoops(collapseGroups(spec, collapsed), loopFold.folded);
    if (!spec.checkpoints?.length) return shown;
    const checkpoints = spec.checkpoints.flatMap((c) => {
      const after = mapping.toView(c.after);
      return after ? [{ ...c, after }] : [];
    });
    return { ...shown, checkpoints };
  }, [spec, collapsed, loopFold.folded, mapping]);
  const layout = useMemo(() => computeLayout(view, fold.folded, loopFold.folded, horizontal), [view, fold.folded, loopFold.folded, horizontal]);
  const starts = useSubprocessStarts(spec);
  // łączenie strzałką: źródło, rodzaj kotwicy, początek i koniec linii (współrzędne kanwy na ekranie)
  const [link, setLink] = useState<{ source: string; mode: LinkMode; sx: number; sy: number; x: number; y: number } | null>(null);
  const [pickedWire, setPickedWire] = useState<string | null>(null);
  const mute = useMuted(processId, spec);
  // oko na kroku: tylko kroki tego rodzaju (stan widokowy na czas oglądania procesu)
  const [focus, setFocus] = useState<{ id: string; kinds: StepKind[] } | null>(null);
  const focusKinds = useMemo(() => (focus?.id === processId ? focus.kinds.filter((k) => spec.steps.some((s) => s.kind === k)) : []), [focus, processId, spec.steps]);
  const hidden = (kind: StepKind | undefined) => focusKinds.length > 0 && (!kind || !focusKinds.includes(kind));
  const [openList, setOpenList] = useState<string | null>(null);

  useEffect(() => {
    if (!picked) return;
    const close = (e: KeyboardEvent) => e.key === "Escape" && setPicked(null);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [picked]);

  const title = (id: string | undefined) => spec.steps.find((s) => s.id === id)?.title ?? "";
  const poolName = (id: string) => (id === SYSTEM_POOL ? t("process.pool.system") : pools.find((p) => p.id === id)?.name || t("process.pool.agent"));

  /** Zmiana układu strzałek: „Połącz” idzie za miejscem, w którym gałęzie się schodzą. */
  const change = (next: ProcessSpec) => onChange(syncJoins(spec, next));

  const insert = (slot: Slot, kind: StepKind) => {
    const out = insertStep(spec, slot, kind, t(`process.kind.${kind}`), undefined, t("process.kind.loop_end"));
    setPicked(null);
    if (!out) return;
    change(out.spec);
    setNotice(t("process.drag.inserted", { kind: t(`process.kind.${kind}`) }));
  };

  // ---- przeciąganie: opis miejsca, decyzja, upuszczenie (sesja czyta zawsze najnowszą definicję)
  /** Zmiana toru zadania manualnego to wybór asystenta, więc mówi o nim wprost. */
  const laneLabel = (p: InsertPoint) =>
    spec.steps.find((s) => s.id === p.move)?.kind !== "manual"
      ? t("process.drag.lane", { pool: poolName(p.pool) })
      : p.pool === SYSTEM_POOL
        ? t("process.drag.no_assistant")
        : t("process.drag.assistant", { name: poolName(p.pool) });
  const where = (p: InsertPoint, pool: string | null) => {
    const base = p.move
      ? laneLabel(p)
      : p.edge
      ? t("process.drag.edge", { a: title(spec.edges.find((e) => e.id === p.edge)?.source), b: title(spec.edges.find((e) => e.id === p.edge)?.target) })
      : p.before
        ? t("process.drag.before", { name: title(p.before) })
        : p.after
          ? t(branches(spec.steps.find((s) => s.id === p.after)?.kind) ? "process.drag.branch" : "process.drag.after", { name: title(p.after) })
          : t("process.drag.pool");
    return pool ? `${base} · ${poolName(pool)}` : base;
  };
  const verdict = (payload: DragPayload, key: string) => {
    const p = layout.points.find((x) => x.key === key);
    if (!p) return { ok: false, text: t("process.drag.unavailable") };
    if (p.move) {
      const ok = payload.kind === "step" && payload.id === p.move && moveToPool(spec, p.move, p.pool) !== null;
      return ok ? { ok: true, text: where(p, null) } : { ok: false, text: t("process.drag.unavailable") };
    }
    if (!fits(payload.step, p)) return { ok: false, text: t("process.drag.end_only") };
    if (payload.kind === "step" && sameSpot(spec, payload.id, p)) return { ok: false, text: t("process.drag.same") };
    const pool = poolFor(spec, p, payload.step);
    const possible = payload.kind === "palette" ? pool !== null : moveStep(spec, payload.id, p) !== null;
    return possible ? { ok: true, text: where(p, pool) } : { ok: false, text: t("process.drag.no_pool") };
  };
  const latest = useRef({ verdict, layout, spec, insert, change });
  latest.current = { verdict, layout, spec, insert, change };
  useEffect(
    () =>
      dragStore.setSession({
        valid: (payload) => new Set(latest.current.layout.points.filter((p) => latest.current.verdict(payload, p.key).ok).map((p) => p.key)),
        check: (payload, key) => latest.current.verdict(payload, key),
        drop: (payload, key) => {
          const { layout: l, spec: sp } = latest.current;
          const p = l.points.find((x) => x.key === key);
          if (!p) return;
          if (payload.kind === "palette") return latest.current.insert(p, payload.step);
          const moved = p.move ? moveToPool(sp, payload.id, p.pool) : moveStep(sp, payload.id, p);
          if (!moved) return;
          latest.current.change(moved);
          setNotice(t("process.drag.moved", { name: payload.label }));
        },
        missed: () => setNotice(t("process.drag.cancelled")),
      }),
    [], // eslint-disable-line react-hooks/exhaustive-deps -- sesja czyta `latest`
  );

  const rf = useReactFlow();
  const lineEdit = useLineEditing({
    spec,
    view,
    layout,
    toReal: mapping.toReal,
    box,
    onChange,
    onOpen: onOpenCheckpoint,
    onNotice: setNotice,
    onRemoved: (before, message) => setUndo({ spec: before, name: "", message }),
  });
  const lineRef = useRef(lineEdit);
  lineRef.current = lineEdit;
  const lineHandlers = useMemo<LineHandlers>(
    () => ({
      open: onOpenCheckpoint ? (id) => latestOpen.current?.(id) : undefined,
      remove: (id) => lineRef.current.remove(id),
      press: (id, e) => lineRef.current.press(id, e),
      nudge: (id, step) => lineRef.current.nudge(id, step),
    }),
    [!!onOpenCheckpoint], // eslint-disable-line react-hooks/exhaustive-deps -- reszta czytana z referencji
  );
  const latestOpen = useRef(onOpenCheckpoint);
  latestOpen.current = onOpenCheckpoint;
  const show = useRef<(duration?: number) => void>(() => undefined);
  show.current = (duration) => {
    const nodes = changed && [...changed].map((id) => ({ id: `step:${id}` })).filter((n) => rf.getNode(n.id));
    void rf.fitView({ padding: 0.12, maxZoom: 1, minZoom: 0.4, duration, ...(nodes?.length ? { nodes } : {}) });
  };
  // widok rusza się tylko, gdy zmienił się zestaw kroków, nie po każdym odświeżeniu definicji
  const changedKey = changed ? [...changed].sort().join() : "";
  // podgląd przebiegu: gdy trwające albo wybrany krok uciekły poza ekran, widok do nich podjeżdża
  const watched = trail ? [...new Set([trail.current, ...(trail.active ?? [])])].filter(Boolean).sort().join() : "";
  useEffect(() => {
    if (!follow || !watched) return;
    const id = setTimeout(() => {
      const nodes = watched.split(",").flatMap((step) => rf.getNode(`step:${step}`) ?? []);
      const el = box.current;
      if (!el) return;
      const { x, y, zoom } = rf.getViewport();
      // sprawdza punkt kontrolny: widok idzie do etykiety jego linii
      const line = latest.current.layout.lines.find((l) => watched.split(",").includes(l.id));
      if (line) {
        const flat = latest.current.layout.horizontal;
        const left = flat ? line.y - 80 : pillSpot(line);
        const top = flat ? pillSpot(line, 34) + 17 : line.y;
        const inside = left * zoom + x >= 0 && (left + 160) * zoom + x <= el.clientWidth && top * zoom + y >= 0 && top * zoom + y <= el.clientHeight;
        if (!inside) void rf.setCenter(left + (flat ? 80 : 140), top, { zoom: Math.min(1, zoom), duration: 300 });
        return;
      }
      if (!nodes.length) return;
      const seen = nodes.every((n) => {
        const left = n.position.x * zoom + x;
        const top = n.position.y * zoom + y;
        return left >= 0 && top >= 0 && left + (n.width ?? 0) * zoom <= el.clientWidth && top + (n.height ?? 0) * zoom <= el.clientHeight;
      });
      if (!seen) void rf.fitView({ nodes, padding: 0.2, maxZoom: Math.min(1, zoom), minZoom: 0.3, duration: 300 });
    }, 250);
    return () => clearTimeout(id);
  }, [follow, watched, rf]);
  useEffect(() => {
    if (!follow || !changedKey) return;
    // po ułożeniu nowych kroków na schemacie
    const id = setTimeout(() => show.current(600), 80);
    return () => clearTimeout(id);
  }, [follow, changedKey]);
  useEffect(() => {
    const el = box.current;
    if (!(fitOnResize || follow) || !el || typeof ResizeObserver === "undefined") return;
    let frame = 0;
    let first = true;
    const obs = new ResizeObserver(() => {
      // pierwszy pomiar to start (onInit ustawia widok), dalej dopasowanie przy każdej zmianie rozmiaru
      if (first) return void (first = false);
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => (follow ? show.current() : void rf.fitView({ padding: 0.12, maxZoom: 1 })));
    });
    obs.observe(el);
    return () => {
      cancelAnimationFrame(frame);
      obs.disconnect();
    };
  }, [fitOnResize, follow, rf]);
  const drag = useDragState();
  // auto-przesuwanie widoku, gdy przeciągany element jest przy krawędzi kanwy
  useEffect(() => {
    if (drag.phase !== "active") return;
    let frame = 0;
    const tick = () => {
      const rect = box.current?.getBoundingClientRect();
      const pos = dragStore.getPos();
      if (rect) {
        const { dx, dy } = edgePanDelta(rect, pos.x, pos.y);
        if (dx || dy) {
          const vp = rf.getViewport();
          void rf.setViewport({ x: vp.x + dx, y: vp.y + dy, zoom: vp.zoom });
          dragStore.refresh();
        }
      }
      frame = window.requestAnimationFrame(tick);
    };
    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [drag.phase, rf]);
  // układ poziomy: samo kółko przesuwa w bok, dopóki proces mieści się w wysokości
  useEffect(() => {
    const el = box.current;
    if (!horizontal || !el) return;
    const wheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey || Math.abs(e.deltaY) <= Math.abs(e.deltaX) || !(e.target as Element).closest(".react-flow") || (e.target as Element).closest(".nowheel")) return;
      const vp = rf.getViewport();
      if (latest.current.layout.height * vp.zoom > el.clientHeight) return;
      e.preventDefault();
      e.stopPropagation();
      setPicked(null);
      void rf.setViewport({ ...vp, x: vp.x - e.deltaY * (e.deltaMode === 1 ? 20 : 1) });
    };
    el.addEventListener("wheel", wheel, { capture: true, passive: false });
    return () => el.removeEventListener("wheel", wheel, { capture: true });
  }, [horizontal, rf]);
  const point = layout.points.find((p) => p.key === picked);
  const menuAt = point && box.current ? (() => {
    const at = rf.flowToScreenPosition({ x: point.x, y: point.y });
    const base = box.current.getBoundingClientRect();
    return { left: Math.min(at.x - base.left + 16, base.width - 232), top: Math.max(8, Math.min(at.y - base.top - 12, base.height - 336)) };
  })() : null;

  const [removingPool, setRemovingPool] = useState<string | null>(null);
  const removeOnCanvas = (id: string) => {
    const name = title(id);
    change(detachStep(spec, id));
    setUndo({ spec, name });
    setNotice(t("process.step.removed", { name }));
  };
  const confirmRemovePool = () => {
    if (!removingPool) return;
    const name = poolName(removingPool);
    change(removePool(spec, removingPool));
    setRemovingPool(null);
    setUndo(null);
    setNotice(t("process.pool.removed", { name }));
  };
  const restore = () => {
    if (!undo) return;
    onChange(undo.spec);
    setNotice(t("process.undone", { name: undo.name || t("checkpoint.name") }));
    setUndo(null);
  };

  const local = (clientX: number, clientY: number) => {
    const r = box.current?.getBoundingClientRect();
    return { x: clientX - (r?.left ?? 0), y: clientY - (r?.top ?? 0) };
  };
  const finishLink = (target: string | null) => {
    const cur = linkRef.current;
    setLink(null);
    if (!cur || !target) return;
    const { spec: sp, change: apply } = latest.current;
    const next = connectSteps(sp, cur.source, target, cur.mode);
    if (!next) return setNotice(t("process.link.unavailable"));
    apply(next);
    setNotice(t("process.link.done", { a: sp.steps.find((s) => s.id === cur.source)?.title ?? "", b: sp.steps.find((s) => s.id === target)?.title ?? "" }));
  };
  const linkRef = useRef(link);
  linkRef.current = link;
  const finishRef = useRef(finishLink);
  finishRef.current = finishLink;
  // linia idzie za wskaźnikiem; puszczenie nad krokiem łączy, gdzie indziej — anuluje (klik bez ruchu: tryb klikania)
  useEffect(() => {
    if (!link) return;
    let moved = false;
    const start = { x: link.x, y: link.y };
    const move = (e: PointerEvent) => {
      const p = local(e.clientX, e.clientY);
      if (Math.abs(p.x - start.x) + Math.abs(p.y - start.y) > 4) moved = true;
      setLink((cur) => (cur ? { ...cur, x: p.x, y: p.y } : cur));
    };
    const up = (e: PointerEvent) => {
      if (!moved) return;
      const hit = document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-step-id]");
      finishRef.current(hit?.getAttribute("data-step-id") ?? null);
    };
    const key = (e: KeyboardEvent) => e.key === "Escape" && setLink(null);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("keydown", key);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- jedna sesja na jedno łączenie
  }, [link?.source, link?.mode]);
  useEffect(() => {
    if (!pickedWire) return;
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPickedWire(null);
      if (e.key === "Delete" && !readOnly) {
        onChange(syncJoins(spec, removeEdge(spec, pickedWire)));
        setPickedWire(null);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [pickedWire, spec, onChange, readOnly]);

  const api: CanvasApi = {
    style,
    horizontal,
    readOnly,
    openStep: (id) => (!pick || pick.selectable.has(id) ? onOpenStep(id) : undefined),
    removeStep: removeOnCanvas,
    setJoinMode: (id, join_mode) => onChange({ ...spec, steps: spec.steps.map((s) => (s.id === id ? { ...s, join_mode } : s)) }),
    linking: link && { source: link.source, mode: link.mode },
    startLink: (source, mode, anchor, e) => {
      const r = anchor.getBoundingClientRect();
      const s = local(r.left + r.width / 2, r.top + r.height / 2);
      const p = e ? local(e.clientX, e.clientY) : s;
      setPickedWire(null);
      setPicked(null);
      setLink({ source, mode, sx: s.x, sy: s.y, x: p.x, y: p.y });
      setNotice(t("process.link.started", { name: title(source) }));
    },
    finishLink: (target) => finishLink(target),
    pickedWire,
    pickWire: (id) => {
      setPicked(null);
      setPickedWire(id);
    },
    removeEdge: (id) => {
      change(removeEdge(spec, id));
      setPickedWire(null);
      setNotice(t("process.link.removed"));
    },
    toggleMute: (id) => {
      const e = spec.edges.find((x) => x.id === id);
      const path = t("process.mute.path", { a: title(e?.source), b: title(e?.target) });
      setNotice(t(mute.toggle(id) ? "process.mute.hidden" : "process.mute.shown", { path }));
    },
    dimLevel: mute.dimLevel,
    openList,
    setOpenList,
    toggleGroup: (id, open) => {
      grouping.toggle(id, open);
      setNotice(t(open ? "process.group.opened" : "process.group.closed", { name: title(id) }));
    },
    openStart: onOpenStart,
    openPool: onOpenPool,
    openAgent: onOpenAgent,
    askRemovePool: setRemovingPool,
    foldPool: (id, on) => {
      fold.toggle(id, on);
      setNotice(t(on ? "process.pool.folded_notice" : "process.pool.unfolded_notice", { name: poolName(id) }));
    },
    foldLoop: (id, on) => {
      loopFold.toggle(id, on);
      setNotice(t(on ? "process.loop.folded_notice" : "process.loop.unfolded_notice", { name: title(id) }));
    },
    foldOthers: (id) => {
      fold.foldOthers(id, spec.pools.map((p) => p.id));
      setNotice(t("process.pool.others_notice", { name: poolName(id) }));
    },
    pick: (p) => setPicked((cur) => (cur === p.key ? null : p.key)),
    picked,
  };

  const nodes = useMemo<CanvasNode[]>(() => {
    // neutral: gałęzie w jednym kolorze (rozróżniają je etykiety)
    const palette: readonly string[] = CANVAS_THEMES[style].branches ?? BRANCH_COLORS[theme];
    const byId = new Map(spec.steps.map((s) => [s.id, s]));
    const closed = new Set(collapsed.map((g) => g.id));
    const groupOf = (id: string) => {
      const g = grouping.groups.find((x) => x.id === id);
      return g ? { expanded: !closed.has(g.id), items: g.ids.map((x) => ({ id: x, title: byId.get(x)?.title ?? x })) } : undefined;
    };
    const wires: Wire[] = layout.routes.map((r) => {
      const e = spec.edges.find((x) => x.id === r.id);
      const src = byId.get(e?.source ?? "");
      const common = {
        id: r.id,
        path: r.path,
        mid: r.label,
        removable: !readOnly && !!e,
        removeLabel: t("process.link.remove", { a: title(e?.source), b: title(e?.target) }),
        mutable: !!e && !trail,
        dim: (trail ? !trail.edges.has(r.id) : mute.muted.edges.has(r.id)) || hidden(src?.kind) || hidden(byId.get(e?.target ?? "")?.kind),
        eye: e?.kind === "error" || branches(src?.kind),
        between: t("process.mute.path", { a: title(e?.source), b: title(e?.target) }),
      };
      if (e?.kind === "error") return { ...common, color: "rgb(var(--danger))", dash: "2 5", label: t("process.wire.error"), labelPos: r.label, outlined: true };
      if (e?.kind === "rework" && src?.kind === "wait") return { ...common, color: "rgb(var(--muted))", dash: "3 4", label: t("process.wire.retry"), labelPos: r.label, outlined: true };
      if (e?.kind === "rework") return { ...common, color: "rgb(var(--reject))", dash: "6 5", label: t(src?.approval || src?.kind === "review" ? "process.wire.rejected" : "process.wire.rework"), labelPos: r.label, outlined: true };
      if (src && branches(src.kind)) {
        const ways = spec.edges.filter((x) => x.source === src.id && x.kind === "next");
        const at = ways.findIndex((x) => x.id === r.id);
        const color = palette[at % palette.length] ?? palette[0]!;
        if (src.kind === "fork") {
          const when = e?.when ? describeRule(e.when, spec, t) : (e?.condition ?? "");
          const name = src.branch_names?.[at] ?? "";
          return { ...common, color, label: [name, when].filter(Boolean).join(": ") || t("process.fork.branch_default", { n: at + 1 }), labelPos: r.label, outlined: true };
        }
        return { ...common, color, label: e?.when ? describeRule(e.when, spec, t) : e?.condition || (ways.length > 1 ? t("process.gate.otherwise_short") : ""), labelPos: r.label, outlined: true };
      }
      if (src?.approval) return { ...common, color: "rgb(var(--success))", label: t("process.wire.accepted"), labelPos: r.label, outlined: true };
      return { ...common, color: "rgb(var(--muted))", label: "", labelPos: null, outlined: false };
    });
    if (layout.start?.wire) wires.unshift({ id: "start", path: layout.start.wire, color: "rgb(var(--success))", label: "", labelPos: null, outlined: false });
    for (const w of wires) {
      const gap = timing?.edges[w.id];
      if (gap) w.time = timing.waited(gap);
    }
    for (const w of wires) if (trail?.flight?.has(w.id)) w.flying = true;
    if (style === "neutral") for (const w of wires) w.path = sharpen(w.path);
    const points = layout.points.map((p) => ({
      ...p,
      aria: p.move
        ? laneLabel(p)
        : p.edge
        ? t("process.plus.edge", { a: title(spec.edges.find((e) => e.id === p.edge)?.source), b: title(spec.edges.find((e) => e.id === p.edge)?.target) })
        : p.before
          ? t("process.plus.before", { name: title(p.before) })
          : p.after
            ? t(branches(byId.get(p.after)?.kind) ? "process.plus.branch" : "process.plus.after", { name: title(p.after) })
            : t("process.plus.pool", { name: poolName(p.pool) }),
    }));
    const poolNodes: PoolCanvasNode[] = layout.pools.map((pl) => {
      // flagi i nazwa z definicji (aktualne od razu), agent i awatar z odpowiedzi serwera
      const def = spec.pools.find((p) => p.id === pl.id);
      const out = pools.find((p) => p.id === pl.id) ?? { id: pl.id, name: "", agent_id: def?.agent_id ?? null, agent_name: null, avatar: null, missing: !def?.system };
      const pool = { ...out, system: !!def?.system, error: !!def?.error, missing: def?.system ? false : out.missing };
      return { id: `pool:${pl.id}`, type: "pool", position: { x: pl.rect.x, y: pl.rect.y }, width: pl.rect.w, height: pl.rect.h, data: { pool, models: timing?.pools[pl.id], count: pl.stepIds.length, folded: !!pl.folded, others: layout.pools.some((x) => x.id !== pl.id && !x.folded) }, draggable: false, selectable: false, focusable: false, zIndex: 0 };
    });
    const wireNode: WiresCanvasNode = { id: "wires", type: "wires", position: { x: 0, y: 0 }, width: layout.width, height: layout.height, data: { width: layout.width, height: layout.height, wires, points: readOnly ? [] : points }, draggable: false, selectable: false, focusable: false, zIndex: 5 };
    const foldedPools = new Set(layout.pools.filter((p) => p.folded).map((p) => p.id));
    const assistantOf = (step: { kind: StepKind; pool: string }) => {
      const out = step.kind === "manual" && !spec.pools.find((p) => p.id === step.pool)?.system ? pools.find((p) => p.id === step.pool) : undefined;
      return out?.agent_name ? { name: out.agent_name, avatar: out.avatar } : null;
    };
    const stepNodes: StepCanvasNode[] = [...layout.steps.values()].map((place) => {
      const step = byId.get(place.id)!;
      const mini = foldedPools.has(place.pool);
      const group = groupOf(step.id);
      const time = timing && stepTime(timing, group && !group.expanded ? group.items.map((x) => x.id) : [step.id]);
      return {
        id: `step:${step.id}`,
        type: "step",
        position: { x: place.rect.x, y: place.rect.y },
        width: place.rect.w,
        height: place.rect.h,
        data: { mini, time, step, group, issues: issues.filter((i) => [step.id, ...(groupOf(step.id)?.items.map((x) => x.id) ?? [])].includes(String(i.params.step)) && !isStartIssue(i)).map((i) => i.message), dim: (trail ? !(groupOf(step.id)?.items.map((x) => x.id) ?? [step.id]).some((x) => trail.steps.has(x)) : mute.muted.steps.has(step.id)) || hidden(step.kind) || (!!pick && !pick.selectable.has(step.id) && step.id !== pick.current), mark: pick ? (step.id === pick.current ? "current" : step.id === pick.selected ? "selected" : undefined) : trail && (groupOf(step.id)?.items.map((x) => x.id) ?? [step.id]).some((x) => x === trail.current || trail.active?.has(x)) ? "current" : changed && (groupOf(step.id)?.items.map((x) => x.id) ?? [step.id]).some((x) => changed.has(x)) ? "selected" : undefined, assistant: assistantOf(step), startAgent: step.kind === "subprocess" && step.process_id && starts[step.process_id] ? { name: starts[step.process_id]!.name, avatar: starts[step.process_id]!.avatar ?? null } : null },
        draggable: false,
        selectable: false,
        focusable: false,
        zIndex: openList === step.id ? 30 : 10,
      };
    });
    const start = layout.start;
    const startNodes: StartCanvasNode[] = start
      ? [
          {
            id: "start",
            type: "start",
            position: { x: start.rect.x, y: start.rect.y },
            width: start.rect.w,
            height: start.rect.h,
            data: { trigger: triggerOf(spec), issues: issues.filter(isStartIssue).map((i) => i.message) },
            draggable: false,
            selectable: false,
            focusable: false,
            zIndex: 10,
          },
        ]
      : [];
    const sizes = loopSizes(spec);
    const loopNodes: LoopCanvasNode[] = layout.loops.map((l) => ({ id: `loop:${l.id}`, type: "loop", position: { x: l.rect.x, y: l.rect.y }, width: l.rect.w, height: l.rect.h, data: { loopId: l.id, title: title(l.id), folded: l.folded, size: sizes.get(l.id) ?? 0, depth: l.depth, dim: hidden("loop") }, draggable: false, selectable: false, focusable: false, zIndex: 1 + l.depth }));
    const ghost = lineEdit.drag?.y != null ? { y: lineEdit.drag.y, x1: ((horizontal ? layout.pools[0]?.rect.y : layout.pools[0]?.rect.x) ?? 0) - 20, x2: horizontal ? layout.height : layout.width } : null;
    const lineNodes: LinesCanvasNode[] =
      layout.lines.length || ghost
        ? [
            {
              id: "lines",
              type: "lines",
              position: { x: 0, y: 0 },
              width: layout.width,
              height: layout.height,
              data: {
                width: layout.width,
                height: layout.height,
                lines: layout.lines.map((l) => ({ ...l, title: spec.checkpoints?.find((c) => c.id === l.id)?.title ?? "", state: marks ? (marks[l.id] ?? "ahead") : undefined })),
                ghost,
                moving: lineEdit.drag?.id ?? null,
                editable: !readOnly,
                horizontal,
                handlers: lineHandlers,
              },
              draggable: false,
              selectable: false,
              focusable: false,
              zIndex: 6,
            },
          ]
        : [];
    return [...poolNodes, ...loopNodes, wireNode, ...lineNodes, ...stepNodes, ...startNodes];
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `t` i nazwy są stabilne dla tej samej definicji
  }, [layout, spec, pools, issues, theme, style, mute.muted, starts, collapsed, grouping.groups, focusKinds, openList, pick, trail, changed, marks, timing, readOnly, lineEdit.drag, lineHandlers]);

  return (
    <CanvasContext.Provider value={api}>
      <div data-canvas-style={style} data-canvas-photo={photo ? "" : undefined} style={photo ? ({ "--canvas-photo": `url("${photoUrl(style, "canvas")}")` } as CSSProperties) : undefined} data-direction={horizontal ? "horizontal" : "vertical"} className={cn("flex overflow-hidden rounded-lg border border-border", heightClass ?? "h-[calc(100dvh-11.5rem)] min-h-[28rem]")}>
        {(!readOnly || busy) && (
          <div className={cn("flex transition-opacity motion-reduce:transition-none", busy && "opacity-50")} {...(busy ? { inert: "" } : {})}>
            <Palette
              spec={spec}
              onAddLine={lineEdit.add}
              onPressLine={(e) => lineEdit.press(null, e)}
              focusKinds={focusKinds}
              onFocus={(kind) => {
                const kinds = focusKinds.includes(kind) ? focusKinds.filter((k) => k !== kind) : [...focusKinds, kind];
                setFocus(kinds.length ? { id: processId, kinds } : null);
                setNotice(kinds.length ? t("process.focus.hidden", { kind: kinds.map((k) => t(`process.kind.${k}`)).join(", ") }) : t("process.focus.shown"));
              }}
              onAdd={(kind) => {
                // klik: na końcu procesu (pool z palety dobiera `poolFor`)
                insert({}, kind);
              }}
            />
          </div>
        )}
        <div ref={box} id={boxId} className="abpm-canvas relative min-w-0 flex-1 overflow-hidden" role="group" aria-label={t("process.flow")}>
          <ReactFlow<CanvasNode>
            nodes={nodes}
            edges={[]}
            nodeTypes={nodeTypes}
            colorMode={theme}
            onInit={(rf) => {
              // start czytelny: szerokość dopasowana (najwyżej 100%), widok od góry procesu
              const w = box.current?.clientWidth ?? 0;
              if (!w) return;
              if (preview) {
                const h = box.current?.clientHeight ?? 0;
                const all = Math.min(1, (w - 16) / layout.width, (h - 16) / layout.height);
                return void rf.setViewport({ x: (w - layout.width * all) / 2, y: (h - layout.height * all) / 2, zoom: all });
              }
              if (horizontal) {
                // poziomo: wysokość dopasowana, widok od początku procesu
                const h = box.current?.clientHeight ?? 0;
                const fit = Math.max(0.5, Math.min(1, (h - 40) / layout.height));
                return void rf.setViewport({ x: 8, y: Math.max(TOOLS_ROOM, (h - layout.height * fit) / 2), zoom: fit });
              }
              const zoom = Math.max(0.5, Math.min(1, (w - 24) / layout.width));
              void rf.setViewport({ x: Math.max(12, (w - layout.width * zoom) / 2), y: TOOLS_ROOM, zoom });
            }}
            minZoom={0.2}
            maxZoom={1.6}
            nodesDraggable={false}
            nodesConnectable={false}
            nodesFocusable={false}
            edgesFocusable={false}
            elementsSelectable={false}
            deleteKeyCode={null}
            selectionKeyCode={null}
            multiSelectionKeyCode={null}
            zoomOnDoubleClick={false}
            panOnScroll
            onPaneClick={() => {
              setPicked(null);
              setPickedWire(null);
              if (link) setLink(null);
            }}
            onMoveStart={() => setPicked(null)}
            proOptions={{ hideAttribution: true }}
          >
            <Background variant={BackgroundVariant.Dots} gap={28} size={1.5} />
            {wide && !trail && !preview && <MiniMap nodeBorderRadius={style === "neutral" ? 0 : undefined} ariaLabel={t("process.minimap")} pannable zoomable nodeColor={(n) => (n.type === "step" ? "rgb(var(--muted) / 0.6)" : "transparent")} />}
            {horizontal && !preview && <CanvasScrollbars controls={boxId} width={layout.width} height={layout.height} />}
            {!preview && <ViewControls spec={spec} view={mute} focused={focusKinds.length > 0} onClearFocus={() => setFocus(null)}
              onNotice={setNotice}
              onUnfoldAll={
                fold.folded.size > 0
                  ? () => {
                      fold.unfoldAll();
                      setNotice(t("process.pool.unfold_all_notice"));
                    }
                  : undefined
              }
            />}
            {undo && (
              <Panel position="top-center" className="!mt-3">
                <div className="flex items-center gap-3 rounded-lg border border-border bg-surface px-3 py-2 text-sm shadow-glow animate-fade-in">
                  <span>{undo.message ?? t("process.step.removed", { name: undo.name })}</span>
                  <button type="button" onClick={restore} className="nopan font-semibold link">
                    {t("process.undo")}
                  </button>
                </div>
              </Panel>
            )}
            <ConfirmDialog
              open={removingPool !== null}
              onOpenChange={(open) => !open && setRemovingPool(null)}
              title={t("process.pool.delete_title")}
              message={t("process.pool.delete_confirm", { count: spec.steps.filter((s) => s.pool === removingPool).length })}
              confirmLabel={t("common.delete")}
              onConfirm={confirmRemovePool}
            />
            <IssuesPanel issues={issues} onOpenStep={onOpenStep} onOpenPool={onOpenPool} onOpenStart={onOpenStart} />
          </ReactFlow>
          <div role="status" className="sr-only">
            {notice}
          </div>
          <DragLayer />
          {link && (
            <svg aria-hidden className="pointer-events-none absolute inset-0 z-30 h-full w-full overflow-visible">
              <defs>
                <marker id="abpm-link-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
                  <path d="M 0 0 L 10 5 L 0 10 z" fill={LINK_COLORS[link.mode]} />
                </marker>
              </defs>
              <path
                d={`M ${link.sx} ${link.sy} C ${link.sx + 60} ${link.sy}, ${link.x - 60} ${link.y}, ${link.x} ${link.y}`}
                fill="none"
                stroke={LINK_COLORS[link.mode]}
                strokeWidth={2.5}
                strokeDasharray="6 4"
                markerEnd="url(#abpm-link-arrow)"
              />
            </svg>
          )}
          {point && (
            <div className="absolute z-20" style={menuAt ?? { left: 16, top: 16 }}>
              <KindMenu spec={spec} point={point} poolName={poolName} onPick={insert} onClose={() => setPicked(null)} />
            </div>
          )}
        </div>
      </div>
    </CanvasContext.Provider>
  );
}

/**
 * Kanwa procesu (adaptacja kanwy xbpm): poole jako pionowe pasy, kroki ułożone automatycznie z grafu,
 * przewody z kolorami gałęzi, zwroty do poprawki przerywane; nowe kroki z palety (przeciągnij na „+”)
 * albo z menu „+”. Bez poziomego paska — przesuwanie i powiększanie widoku jak w React Flow.
 */
export function ProcessCanvas(props: Props) {
  const direction = useCanvasDirection();
  return (
    // zmiana układu zaczyna widok od nowa (początek procesu)
    <ReactFlowProvider key={direction}>
      <Canvas {...props} />
    </ReactFlowProvider>
  );
}
