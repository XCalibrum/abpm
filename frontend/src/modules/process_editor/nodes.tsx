// SPDX-License-Identifier: LicenseRef-ABPM
import type { Node, NodeProps } from "@xyflow/react";
import { AlertTriangle, Cpu, Ban, ChevronsDownUp, ChevronsLeftRight, ChevronsRightLeft, ChevronsUpDown, Shrink, Cog, Code, Eye, EyeOff, Database, DatabaseZap, Plug, Flag, GitFork, Hourglass, ClipboardList, Megaphone, ListTodo, MapPin, Play, MessageCircleQuestion, OctagonAlert, ScanEye, Plus, Settings2, Trash2, UserCheck, Workflow, type LucideIcon, MessageCircle, UserRound, Repeat, RotateCcw, CheckCheck, Merge, Split, Zap } from "lucide-react";
import { createContext, memo, useContext, useId, type CSSProperties } from "react";
import { createPortal } from "react-dom";
import { AgentAvatar, AVATAR_HEX } from "@/modules/agents/AgentAvatar";
import { inputCount, formOf } from "@/modules/forms";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useCanvasStyle, type CanvasStyle } from "@/shared/look";
import { CANVAS_THEMES } from "./canvasThemes";
import type { StepTimeView } from "./canvasTiming";
import type { InsertPoint } from "./layout";
import { dragStore, useDragPos, useDragState } from "./pointerDnd";
import { formatMinutes, type LinkMode, type PoolOut, type Step, type StepKind, type Trigger } from "./processApi";

export const KIND_ICONS: Record<StepKind, LucideIcon> = {
  task: ListTodo,
  manual: ClipboardList,
  review: ScanEye,
  gate: GitFork,
  wait: Hourglass,
  subprocess: Workflow,
  object_save: DatabaseZap,
  object_read: Database,
  service_call: Plug,
  script: Code,
  publish: Megaphone,
  loop: Repeat,
  loop_end: RotateCcw,
  fork: Split,
  join: Merge,
  end: Flag,
};
/** Kolor rodzaju bloczka (tokeny `--kind-*` w `index.css`, ≥ 4.5:1 w obu motywach): pasek i ikona, rodzaj widać bez czytania. */
const KIND_TONE: Record<StepKind, "agent" | "form" | "object" | "publish" | "sub" | "gate" | "wait" | "end"> = {
  task: "agent",
  manual: "form",
  review: "form",
  gate: "gate",
  wait: "wait",
  subprocess: "sub",
  object_save: "object",
  object_read: "object",
  service_call: "object",
  script: "object",
  publish: "publish",
  loop: "gate",
  loop_end: "gate",
  fork: "gate",
  join: "gate",
  end: "end",
};
// pełne nazwy klas, żeby Tailwind je znalazł
const STRIP = { agent: "bg-kind-agent", form: "bg-kind-form", object: "bg-kind-object", publish: "bg-kind-publish", sub: "bg-kind-sub", gate: "bg-kind-gate", wait: "bg-kind-wait", end: "bg-kind-end" } as const;
const TEXT = { agent: "text-kind-agent", form: "text-kind-form", object: "text-kind-object", publish: "text-kind-publish", sub: "text-kind-sub", gate: "text-kind-gate", wait: "text-kind-wait", end: "text-kind-end" } as const;
export const KIND_STRIP = Object.fromEntries(Object.entries(KIND_TONE).map(([k, tone]) => [k, STRIP[tone]])) as Record<StepKind, string>;
export const KIND_TEXT = Object.fromEntries(Object.entries(KIND_TONE).map(([k, tone]) => [k, TEXT[tone]])) as Record<StepKind, string>;

/** Kolory gałęzi bramki wg indeksu wyjścia (jak `OUTPUT_PALETTE` w xbpm) — ≥ 3:1 względem tła w obu motywach. */
export const BRANCH_COLORS = {
  light: ["#00838f", "#8e24aa", "#2e7d32", "#ad1457", "#3f51b5", "#827717"],
  dark: ["#4dd0e1", "#ce93d8", "#81c784", "#f48fb1", "#9fa8da", "#b5d94f"],
} as const;

/** Udział człowieka w zadaniu — znaczki na karcie i przełączniki w ustawieniach kroku. */
export const HUMAN_OPTIONS = ["ask_human", "approval"] as const;
export type HumanOption = (typeof HUMAN_OPTIONS)[number];
export const HUMAN_ICONS: Record<HumanOption, LucideIcon> = { ask_human: MessageCircleQuestion, approval: UserCheck };

/** Akcje kanwy dostępne w węzłach React Flow. */
export interface CanvasApi {
  /** styl schematu (ustawienie systemowe) */
  style: CanvasStyle;
  /** układ poziomy: pule jako pasy jeden pod drugim, kroki w prawo */
  horizontal?: boolean;
  /** podgląd wersji: bez przeciągania, usuwania, łączenia i punktów „+” */
  readOnly?: boolean;
  openStep: (id: string) => void;
  /** usunięcie kroku prosto z kanwy (z możliwością cofnięcia) */
  removeStep: (id: string) => void;
  /** przełącznik trybu nad „Połącz” */
  setJoinMode: (id: string, mode: "all" | "first") => void;
  /** bloczek startowy — co uruchamia proces */
  openStart: () => void;
  openPool: (id: string) => void;
  /** usunięcie agenta (toru) z procesu, z potwierdzeniem */
  askRemovePool: (id: string) => void;
  /** strona agenta; brak, gdy widok nie prowadzi dalej albo nie ma uprawnienia */
  openAgent?: (agentId: string) => void;
  /** zwinięcie puli (stan widoku): `fold` = zwiń, `others` = zwiń wszystkie poza tą */
  foldPool: (id: string, fold: boolean) => void;
  foldOthers: (id: string) => void;
  /** zwinięcie pętli (stan widoku): kroki z jej środka znikają ze schematu */
  foldLoop: (id: string, fold: boolean) => void;
  /** „+” kliknięty — menu rodzajów kroku */
  pick: (point: InsertPoint) => void;
  picked: string | null;
  /** łączenie: krok, z którego kotwicy ciągnie się strzałka (`null` = nie łączymy) */
  linking: { source: string; mode: LinkMode } | null;
  /** kotwica chwycona (wskaźnik) albo naciśnięta (klawiatura/klik) */
  startLink: (source: string, mode: LinkMode, anchor: HTMLElement, e?: React.PointerEvent) => void;
  /** klik w krok podczas łączenia */
  finishLink: (target: string) => void;
  /** wybrana strzałka (klik) — można ją usunąć */
  pickedWire: string | null;
  pickWire: (id: string | null) => void;
  removeEdge: (id: string) => void;
  /** wygaszanie ścieżek (stan widokowy, działa też w podglądzie wersji) */
  toggleMute: (edgeId: string) => void;
  /** przezroczystość wygaszonych przewodów i kroków */
  dimLevel: number;
  /** grupa jednakowych kroków: rozwinięcie albo zwinięcie (stan widokowy) */
  toggleGroup: (id: string, open: boolean) => void;
  /** krok zwiniętej grupy z otwartą listą kroków (węzeł idzie na wierzch) */
  openList?: string | null;
  setOpenList?: (id: string | null) => void;
}
export const CanvasContext = createContext<CanvasApi | null>(null);
const useCanvas = () => useContext(CanvasContext) as CanvasApi;

// ---------------------------------------------------------------- pool

export type PoolNodeData = { pool: PoolOut; /** podgląd przebiegu: modele AI, które pracowały w puli */ models?: string[]; count: number; folded?: boolean; /** czy są inne pule do zwinięcia */ others?: boolean };
export type PoolCanvasNode = Node<PoolNodeData, "pool">;

/**
 * Pool = pionowy pas jednego agenta (w kolorze awatara). Ścieżka błędu — czerwona ramka i znacznik;
 * pool systemowy (oczekiwania) — szary, bez ustawień.
 */
function PoolNodeImpl({ data }: NodeProps<PoolCanvasNode>) {
  const t = useT();
  const canvas = useCanvas();
  const { pool, models, count, folded, others } = data;
  const used = models?.join(", ");
  const name = pool.system ? t("process.pool.system") : pool.name || pool.agent_name || t("process.pool.agent");
  const hex = canvas.style === "standard" && pool.avatar && !pool.system && !pool.error ? AVATAR_HEX[pool.avatar.color] : null;
  const label = t("process.pool.edit", { name });
  const foldBtn = "nopan grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-surface hover:text-accent";
  if (folded) {
    // wąski pasek: rozwinięcie, liczba kroków i nazwa pionowo
    return (
      <div
        role="group"
        data-pool={pool.error ? "error" : ""}
        aria-label={[t("process.pool.aria", { name, n: count }), t("process.pool.folded")].join(" · ")}
        title={pool.description || undefined}
        className={cn("flex h-full w-full items-center gap-0.5 rounded-2xl border border-dashed", canvas.horizontal ? "flex-row gap-2 px-2" : "flex-col py-1", pool.system ? "border-muted/50 bg-raised/60" : pool.error ? "border-2 border-danger/60 bg-danger/5" : !hex && "border-accent/40 bg-accent/5")}
        style={hex ? { borderColor: `${hex}66`, backgroundColor: `${hex}1f` } : undefined}
      >
        <button type="button" aria-label={t("process.pool.unfold", { name })} title={t("process.pool.unfold", { name })} onClick={() => canvas.foldPool(pool.id, false)} style={{ pointerEvents: "auto" }} className={foldBtn}>
          {canvas.horizontal ? <ChevronsUpDown size={15} aria-hidden /> : <ChevronsLeftRight size={15} aria-hidden />}
        </button>
        {/* kroki zostają jako ikony na pasku (podpowiedź po najechaniu), w nagłówku tylko awatar agenta */}
        <span title={[name, used, pool.description].filter(Boolean).join(" · ")} className="grid h-6 w-6 shrink-0 place-items-center">
          {pool.system ? (
            <Cog size={16} aria-hidden className="text-muted" />
          ) : pool.avatar ? (
            <AgentAvatar id={pool.agent_id ?? undefined} name={pool.agent_name ?? name} color={pool.avatar.color} size={24} />
          ) : (
            <AlertTriangle size={16} aria-hidden className="text-warning" />
          )}
        </span>
      </div>
    );
  }
  const agentId = pool.system || pool.missing ? null : pool.agent_id;
  const openAgent = canvas.openAgent;
  const agentLink = agentId && openAgent ? () => openAgent(agentId) : null;
  const subtitle = pool.system ? t("process.pool.system_hint") : pool.missing ? t("process.pool.missing") : pool.error ? t("process.pool.error") : t("process.pool.agent");
  const avatarMark = (
    <>
        {pool.system ? (
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-muted/15 text-muted">
            <Cog size={16} aria-hidden />
          </span>
        ) : pool.avatar ? (
          <span className="relative shrink-0">
            <AgentAvatar id={pool.agent_id ?? undefined} name={pool.agent_name ?? name} color={pool.avatar.color} size={32} />
            {pool.error && (
              <span aria-hidden className="absolute -bottom-1 -right-1 grid h-4 w-4 place-items-center rounded-full bg-danger text-bg">
                <OctagonAlert size={10} />
              </span>
            )}
          </span>
        ) : (
          <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-lg", pool.missing ? "bg-warning/15 text-warning" : "bg-accent/15 text-accent")}>
            <AlertTriangle size={16} aria-hidden />
          </span>
        )}
    </>
  );
  return (
    <div
      role="group"
      data-pool={pool.error ? "error" : ""}
      aria-label={[t("process.pool.aria", { name, n: count }), pool.error ? t("process.pool.error") : "", pool.system ? t("process.pool.system_hint") : ""].filter(Boolean).join(" · ")}
      title={pool.description || undefined}
      className={cn(
        "relative h-full w-full rounded-2xl border border-dashed",
        others && !canvas.horizontal && "rounded-tr-none",
        pool.system ? "border-muted/50 bg-raised/60" : pool.error ? "border-2 border-danger/60 bg-danger/5" : !hex && (pool.missing ? "border-warning/60 bg-warning/5" : "border-accent/40 bg-accent/5"),
      )}
      style={hex ? { borderColor: `${hex}66`, backgroundColor: `${hex}0d` } : undefined}
    >
      <div
        data-pool-head={pool.error ? "error" : ""}
        className={cn("group/head relative flex items-center gap-2.5 px-3", canvas.horizontal ? "h-full w-[200px] flex-wrap content-center gap-y-1 rounded-l-2xl" : "h-14 rounded-t-2xl", others && !canvas.horizontal && "rounded-tr-none", pool.system ? "bg-raised" : pool.error ? "bg-danger/10" : !hex && "bg-accent/10")}
        style={{ pointerEvents: "auto", ...(hex ? { backgroundColor: `${hex}1f` } : undefined) }}
      >
        {agentLink ? (
          // ten sam cel co nazwa obok, więc poza kolejnością klawiatury
          <button type="button" tabIndex={-1} aria-hidden onClick={agentLink} style={{ pointerEvents: "auto" }} className="nopan shrink-0 rounded-lg">
            {avatarMark}
          </button>
        ) : (
          avatarMark
        )}
        <span className={cn("min-w-0 flex-1", canvas.horizontal && "basis-[120px]")}>
          {agentLink ? (
            <button type="button" aria-label={t("process.pool.agent_open", { name })} title={t("process.pool.agent_open", { name })} onClick={agentLink} style={{ pointerEvents: "auto" }} className="nopan block max-w-full truncate text-left text-sm font-semibold text-text hover:text-accent hover:underline">
              {name}
            </button>
          ) : (
            <span className="block truncate text-sm font-semibold text-text">{name}</span>
          )}
          {used ? (
            <span data-testid="pool-model" title={t("process.pool.models", { models: used })} className="flex items-center gap-1 text-[11px] text-muted">
              <Cpu size={11} aria-hidden className="shrink-0" />
              <span className="truncate">{used}</span>
            </span>
          ) : (
            <span className={cn("block truncate text-[11px]", pool.error ? "font-semibold text-danger" : "text-muted")}>{subtitle}</span>
          )}
        </span>
        <span aria-hidden className="shrink-0 rounded-full bg-surface/80 px-1.5 text-[11px] font-semibold text-muted">
          {count}
        </span>
        {/* przyciski nad torem, dopiero po najechaniu na nagłówek albo przy klawiaturze (na dotyku zawsze);
            `pb-1` zamiast marginesu, żeby kursor nie gubił najechania w przerwie */}
        <div
          data-pool-tools
          style={{ pointerEvents: "auto" }}
          className={cn("absolute bottom-full z-10 pb-1 opacity-0 transition-opacity focus-within:opacity-100 group-hover/head:opacity-100 [@media(hover:none)]:opacity-100", canvas.horizontal ? "left-0" : "right-0")}
        >
          <div className="flex rounded-md border border-border bg-surface shadow-sm">
          {!pool.system && !canvas.readOnly && (
            <button type="button" aria-label={label} title={label} onClick={() => canvas.openPool(pool.id)} style={{ pointerEvents: "auto" }} className={foldBtn}>
              <Settings2 size={15} aria-hidden />
            </button>
          )}
          {!pool.system && !canvas.readOnly && (
            <button type="button" aria-label={t("process.pool.remove", { name })} title={t("process.pool.remove", { name })} onClick={() => canvas.askRemovePool(pool.id)} style={{ pointerEvents: "auto" }} className={cn(foldBtn, "hover:text-danger")}>
              <Trash2 size={15} aria-hidden />
            </button>
          )}
          <button type="button" aria-label={t("process.pool.fold", { name })} title={t("process.pool.fold", { name })} onClick={() => canvas.foldPool(pool.id, true)} style={{ pointerEvents: "auto" }} className={foldBtn}>
            {canvas.horizontal ? <ChevronsDownUp size={15} aria-hidden /> : <ChevronsRightLeft size={15} aria-hidden />}
          </button>
          {others && canvas.horizontal && (
            <button type="button" aria-label={t("process.pool.fold_others", { name })} title={t("process.pool.fold_others", { name })} onClick={() => canvas.foldOthers(pool.id)} style={{ pointerEvents: "auto" }} className={foldBtn}>
              <Shrink size={14} aria-hidden />
            </button>
          )}
          </div>
        </div>
      </div>
      {/* „Zwiń pozostałe” jako zakładka notesu: na zewnątrz poola i zrośnięta z jego ramką (ten sam kolor i linia,
          górna krawędź w jednej linii, bez przerwy, a róg poola w miejscu styku jest prosty) */}
      {others && !canvas.horizontal && (
        <button
          type="button"
          data-pool-tab={pool.error ? "error" : ""}
          aria-label={t("process.pool.fold_others", { name })}
          title={t("process.pool.fold_others", { name })}
          onClick={() => canvas.foldOthers(pool.id)}
          style={{ pointerEvents: "auto", ...(hex ? { borderColor: `${hex}66`, backgroundColor: `${hex}1f` } : undefined) }}
          className={cn(
            "absolute left-full z-10 grid w-5 place-items-center rounded-r-lg border-dashed text-muted transition-colors hover:text-accent",
            pool.error ? "-top-0.5 ml-0.5 h-[58px] border-2 border-l-0 border-danger/60 bg-danger/10" : "-top-px ml-px h-[57px] border border-l-0",
            !pool.error && !hex && (pool.system ? "border-muted/50 bg-raised" : pool.missing ? "border-warning/60 bg-warning/10" : "border-accent/40 bg-accent/10"),
          )}
        >
          <Shrink size={13} aria-hidden />
        </button>
      )}
    </div>
  );
}
export const PoolNode = memo(PoolNodeImpl);

// ---------------------------------------------------------------- krok

export type StepGroupView = { expanded: boolean; items: { id: string; title: string }[] };
export type StepNodeData = { /** krok w zwiniętym poolu: sama ikona z podpowiedzią */ mini?: boolean; /** podgląd przebiegu: czas kroku */ time?: StepTimeView; step: Step; issues: string[]; dim?: boolean; /** wybór źródła: edytowany krok albo wybrany krok */ mark?: "current" | "selected"; /** pierwszy krok grupy jednakowych kroków */ group?: StepGroupView; /** „Uruchom proces”: agent, który zaczyna podproces */ startAgent?: { name: string; avatar: PoolOut["avatar"] } | null; /** zadanie manualne w torze agenta: agent pomaga człowiekowi */ assistant?: { name: string; avatar: PoolOut["avatar"] } | null };
export type StepCanvasNode = Node<StepNodeData, "step">;

/**
 * Krok jako karta: pasek rodzaju, ikona, nazwa, rodzaj; liczba uwag. Klik otwiera ustawienia,
 * przeciągnięcie (≥ 4 px) przenosi krok na wybrany „+”, kosz (po najechaniu) albo Delete usuwa krok. Kotwice po prawej
 * (po najechaniu): przeciągnij strzałkę na inny krok — „dalej” albo „gdy odrzucone”. React Flow wyłącza zdarzenia węzłów, które nie są
 * zaznaczalne ani przeciągalne — karta włącza je sobie sama (`pointerEvents: auto`).
 */
function StepNodeImpl({ data }: NodeProps<StepCanvasNode>) {
  const t = useT();
  const canvas = useCanvas();
  const drag = useDragState();
  const { step, issues, dim, startAgent, assistant, group, mark, time } = data;
  const folded = !!group && !group.expanded;
  // lista zwiniętej grupy: stan w kanwie, bo węzeł z otwartą listą musi leżeć nad kolejnymi krokami
  const listOpen = canvas.openList === step.id;
  const setListOpen = (open: boolean) => canvas.setOpenList?.(open ? step.id : null);
  const Icon = KIND_ICONS[step.kind];
  const human = HUMAN_OPTIONS.filter((h) => step.kind === "task" && step[h]);
  const isSource = drag.phase === "active" && drag.payload?.kind === "step" && drag.payload.id === step.id;
  const linkSource = canvas.linking?.source === step.id;
  const linkTarget = !!canvas.linking && !linkSource;
  // kotwice: „dalej” (każdy krok poza końcem), „gdy odrzucone” (zadanie z akceptacją człowieka)
  const anchors: LinkMode[] = step.kind === "end" ? [] : (step.kind === "task" && step.approval) || (step.kind === "review" && step.allow_reject !== false) ? ["next", "rework", "error"] : ["next", "error"];
  if (data.mini) {
    const tip = [step.title, t(`process.kind.${step.kind}`), time?.text ?? ""].filter((x, i, a) => x && a.indexOf(x) === i).join(" · ");
    return (
      <div data-dim={dim ? "" : undefined} className="h-full w-full" style={dim ? { opacity: canvas.dimLevel } : undefined}>
        <button
          type="button"
          data-step-id={step.id}
          aria-label={[t(`process.kind.${step.kind}`), step.title, issues.length ? t("process.step.issues", { count: issues.length }) : ""].filter(Boolean).join(" · ")}
          title={issues.length ? `${tip}\n${issues.join("\n")}` : tip}
          onClick={() => (canvas.linking ? canvas.finishLink(step.id) : canvas.openStep(step.id))}
          style={{ pointerEvents: "auto" }}
          className={cn("nopan relative grid h-full w-full place-items-center rounded-xl border bg-surface shadow-sm transition-[border-color,box-shadow] hover:border-accent hover:shadow-glow focus-visible:border-accent focus-visible:shadow-glow", issues.length ? "border-danger/60" : "border-field")}
        >
          <Icon size={20} aria-hidden className={KIND_TEXT[step.kind]} />
          {issues.length > 0 && <span aria-hidden className="absolute -right-1.5 -top-1.5 h-3 w-3 rounded-full bg-danger" />}
        </button>
      </div>
    );
  }
  return (
    <div data-dim={dim ? "" : undefined} data-mark={mark} className={cn("group relative h-full w-full animate-fade-in transition-opacity motion-reduce:animate-none", isSource && "opacity-35 grayscale", mark && "rounded-lg ring-2 ring-offset-2 ring-offset-bg", mark === "current" && "ring-warning", mark === "selected" && "ring-accent")} style={dim && !isSource ? { opacity: canvas.dimLevel } : undefined}>
      <button
        type="button"
        data-step-id={step.id}
        aria-label={[t(`process.kind.${step.kind}`), folded ? t("process.group.count", { count: group.items.length }) : "", step.title, human.map((h) => t(`process.human.${h}`)).join(", "), assistant ? t("process.assistant.node", { name: assistant.name }) : "", issues.length ? t("process.step.issues", { count: issues.length }) : "", time?.text ?? ""].filter(Boolean).join(" · ")}
        title={canvas.readOnly ? undefined : issues.join("\n") || t(step.kind === "gate" ? "process.step.hint_gate" : "process.step.hint")}
        aria-expanded={folded ? listOpen : undefined}
        onClick={() => (canvas.linking ? canvas.finishLink(step.id) : folded ? setListOpen(!listOpen) : canvas.openStep(step.id))}
        onKeyDown={(e) => {
          if (e.key === "Delete" && step.kind !== "join") {
            e.preventDefault();
            canvas.removeStep(step.id);
          }
        }}
        onPointerDown={(e) => !canvas.readOnly && !canvas.linking && !folded && dragStore.arm(e, { kind: "step", id: step.id, step: step.kind, label: step.title })}
        style={{ pointerEvents: "auto", touchAction: "none" }}
        className={cn(
          "nopan relative flex h-full w-full items-center gap-2.5 overflow-hidden rounded-xl border bg-gradient-to-b from-raised to-surface pl-4 pr-3 text-left shadow-sm",
          "transition-[transform,box-shadow,border-color] duration-150 hover:-translate-y-0.5 hover:border-accent hover:shadow-glow focus-visible:border-accent focus-visible:shadow-glow motion-reduce:transition-none motion-reduce:hover:translate-y-0",
          linkTarget ? "cursor-crosshair hover:ring-2 hover:ring-accent" : canvas.readOnly ? "cursor-default" : "cursor-grab active:cursor-grabbing",
          linkSource && "ring-2 ring-accent",
          issues.length ? "border-danger/60" : "border-field",
        )}
      >
        <span aria-hidden data-strip="" className={cn("absolute inset-y-0 left-0 w-1.5", KIND_STRIP[step.kind])} />
        <Icon size={22} aria-hidden className={cn("shrink-0", KIND_TEXT[step.kind])} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-semibold leading-tight text-text">{folded ? `${t(`process.kind.${step.kind}`)} ×${group.items.length}` : step.title}</span>
          <span className="block truncate text-[11px] leading-tight text-muted">
            {step.kind === "loop" ? loopSummary(step, t) : step.kind === "wait" ? `${t("process.kind.wait")} · ${formatMinutes(step.wait_minutes ?? 5)}` : step.kind === "manual" || step.kind === "review" || step.kind === "publish" ? `${t(`process.kind.${step.kind}`)} · ${t("process.manual.fields", { count: inputCount(formOf(step.form)) })}` : folded ? group.items.map((x) => x.title).join(", ") : startAgent ? t("process.sub.starts", { name: startAgent.name }) : t(`process.kind.${step.kind}`)}
          </span>
        </span>
        {startAgent && !folded && (
          <span data-testid="sub-agent" title={t("process.sub.starts", { name: startAgent.name })} className="shrink-0">
            <AgentAvatar name={startAgent.name} color={startAgent.avatar?.color ?? "blue"} size={26} />
          </span>
        )}
        {assistant && !folded && (
          // człowiek i agent razem: krok zostaje manualny, agent tylko pomaga
          <span data-testid="step-assistant" title={t("process.assistant.node", { name: assistant.name })} className="flex shrink-0 items-center">
            <span className="grid h-6 w-6 place-items-center rounded-full bg-success/15 text-success">
              <UserRound size={13} aria-hidden />
            </span>
            <span className="relative -ml-1.5">
              <AgentAvatar name={assistant.name} color={assistant.avatar?.color ?? "blue"} size={24} />
              <span aria-hidden className="absolute -bottom-1 -right-1 grid h-3.5 w-3.5 place-items-center rounded-full bg-surface text-accent">
                <MessageCircle size={10} />
              </span>
            </span>
          </span>
        )}
        {human.length > 0 && (
          <span aria-hidden className="flex shrink-0 gap-1">
            {human.map((h) => {
              const HumanIcon = HUMAN_ICONS[h];
              return (
                <span key={h} title={t(`process.human.${h}`)} className="grid h-6 w-6 place-items-center rounded-full bg-success/15 text-success">
                  <HumanIcon size={13} />
                </span>
              );
            })}
          </span>
        )}
      </button>
      {time && (
        <>
          {time.share !== null && (
            // udział w czasie najdłuższego kroku: wąskie gardło widać bez czytania liczb
            <span aria-hidden className="pointer-events-none absolute bottom-0.5 left-3 right-3 h-1 overflow-hidden rounded-full">
              <span data-testid="step-share" className={cn("block h-full rounded-full", time.share >= 1 ? "bg-warning" : "bg-accent/70")} style={{ width: `${Math.max(3, time.share * 100)}%` }} />
            </span>
          )}
          <span data-testid="step-time" className={cn("pointer-events-none absolute -bottom-2.5 right-3 z-10 flex items-center gap-1 whitespace-nowrap rounded-full border bg-surface px-1.5 text-[11px] font-semibold leading-4 tabular-nums shadow-sm", time.share !== null && time.share >= 1 ? "border-warning text-warning" : "border-field text-text")}>
            {time.waiting ? <Hourglass size={10} aria-hidden /> : time.human ? <UserRound size={10} aria-hidden /> : null}
            {time.text}
          </span>
        </>
      )}
      {step.kind === "join" && (
        // dynamiczny element przed „Połącz”: kiedy proces idzie dalej (to widok pola kroku, nie osobny krok)
        <div role="radiogroup" aria-label={t("process.join.mode")} data-testid="join-mode" style={{ pointerEvents: "auto" }} className="nopan absolute -top-3 left-3 flex items-center gap-0.5 rounded-full border border-field bg-surface p-0.5 shadow-sm">
          {(["all", "first"] as const).map((mode) => {
            const on = (step.join_mode ?? "all") === mode;
            const ModeIcon = mode === "all" ? CheckCheck : Zap;
            return (
              <button key={mode} type="button" role="radio" aria-checked={on} aria-label={t(`process.join.${mode}`)} title={t(`process.join.${mode}`)} disabled={canvas.readOnly} onClick={() => canvas.setJoinMode(step.id, mode)} className={cn("flex h-5 items-center gap-1 rounded-full px-1.5 text-[10px] leading-none", on ? "bg-accent/15 text-accent" : "text-muted hover:text-text")}>
                <ModeIcon size={11} aria-hidden />
                {on && t(`process.join.${mode}_short`)}
              </button>
            );
          })}
        </div>
      )}
      {!canvas.readOnly && step.kind !== "join" && <button
        type="button"
        aria-label={t("process.step.remove", { name: step.title })}
        title={t("process.step.remove", { name: step.title })}
        onClick={() => canvas.removeStep(step.id)}
        style={{ pointerEvents: "auto" }}
        className="nopan absolute bottom-1 right-3 grid h-6 w-6 place-items-center rounded-md text-muted opacity-0 transition-opacity hover:bg-danger/10 hover:text-danger focus-visible:opacity-100 group-hover:opacity-100 motion-reduce:transition-none"
      >
        <Trash2 size={13} aria-hidden />
      </button>}
      {group && (
        <button
          type="button"
          aria-label={t(group.expanded ? "process.group.collapse" : "process.group.expand", { count: group.items.length })}
          title={t(group.expanded ? "process.group.collapse" : "process.group.expand", { count: group.items.length })}
          onClick={() => {
            setListOpen(false);
            canvas.toggleGroup(step.id, !group.expanded);
          }}
          style={{ pointerEvents: "auto" }}
          className="nopan absolute -left-2 -top-2 z-10 grid h-6 w-6 place-items-center rounded-full border border-border bg-surface text-muted shadow hover:text-accent"
        >
          {group.expanded ? <ChevronsDownUp size={13} aria-hidden /> : <ChevronsUpDown size={13} aria-hidden />}
        </button>
      )}
      {folded && listOpen && (
        <ul aria-label={t("process.group.steps")} style={{ pointerEvents: "auto" }} className="nopan absolute left-0 right-0 top-full z-20 mt-1 space-y-0.5 rounded-lg border border-border bg-surface p-1 shadow-glow">
          {group.items.map((x) => (
            <li key={x.id}>
              <button type="button" onClick={() => canvas.openStep(x.id)} className="w-full truncate rounded-md px-2 py-1 text-left text-xs hover:bg-raised">
                {x.title}
              </button>
            </li>
          ))}
        </ul>
      )}
      {issues.length > 0 && (
        <span aria-hidden className="pointer-events-none absolute -right-2 -top-2 z-10 flex h-5 min-w-5 items-center justify-center rounded-full bg-danger px-1 text-xs font-semibold text-bg shadow">
          {issues.length}
        </span>
      )}
      {(canvas.readOnly ? [] : anchors).map((mode) => {
        const label = t(`process.link.${mode}`, { name: step.title });
        const active = canvas.linking?.source === step.id && canvas.linking.mode === mode;
        return (
          <button
            key={mode}
            type="button"
            data-anchor={`${step.id}:${mode}`}
            aria-label={label}
            title={label}
            aria-pressed={active}
            onPointerDown={(e) => {
              e.stopPropagation();
              canvas.startLink(step.id, mode, e.currentTarget, e);
            }}
            onClick={(e) => !active && canvas.startLink(step.id, mode, e.currentTarget)}
            style={{ pointerEvents: "auto", touchAction: "none", top: `${anchorTop(anchors, mode)}%` }}
            className={cn(
              "nopan absolute -right-[9px] z-20 grid h-[18px] w-[18px] -translate-y-1/2 cursor-crosshair place-items-center rounded-full border-2 bg-surface shadow-sm transition-[opacity,transform] hover:scale-125 focus-visible:opacity-100 motion-reduce:transition-none",
              mode === "next" ? "border-accent text-accent" : mode === "rework" ? "border-reject text-reject" : "border-danger text-danger",
              active ? "scale-125 opacity-100" : "opacity-0 group-hover:opacity-100",
            )}
          >
            <span aria-hidden className={cn("h-1.5 w-1.5 rounded-full", mode === "next" ? "bg-accent" : mode === "rework" ? "bg-reject" : "bg-danger")} />
          </button>
        );
      })}
    </div>
  );
}
export const StepNode = memo(StepNodeImpl);

/** Wysokość kotwicy (w % wysokości bloczka): dwie kotwice — 38/74, trzy — 28/55/82. */
function anchorTop(anchors: LinkMode[], mode: LinkMode): number {
  const tops = anchors.length >= 3 ? [28, 55, 82] : [38, 74];
  return tops[anchors.indexOf(mode)] ?? 50;
}

// ---------------------------------------------------------------- pętla

type Translate = ReturnType<typeof useT>;

/** Opis „Pętli” na karcie: „Dla każdego elementu” albo „3 razy”, z limitem przejść. */
export function loopSummary(step: Step, t: Translate): string {
  if (step.loop_mode === "count") return step.loop_count_from ? t("process.loop.count_source") : t("process.loop.count_n", { n: step.loop_count ?? 3 });
  return t("process.loop.each");
}

export type LoopNodeData = { loopId: string; title: string; folded: boolean; size: number; depth: number; dim?: boolean };
export type LoopCanvasNode = Node<LoopNodeData, "loop">;

/**
 * Pas pętli pod kartami: obejmuje kroki powtarzane we wszystkich poolach. Z prawej strzałka powrotu „następne
 * przejście”, w lewym górnym rogu nazwa pętli i zwinięcie (wtedy pas obejmuje tylko początek i koniec pętli).
 */
function LoopNodeImpl({ data, width, height }: NodeProps<LoopCanvasNode>) {
  const t = useT();
  const canvas = useCanvas();
  const arrowId = useId();
  const { title, folded, size, depth, dim } = data;
  const w = width ?? 0;
  const h = height ?? 0;
  const x = w - 10;
  const label = t(folded ? "process.loop.unfold" : "process.loop.fold", { name: title });
  return (
    <div
      role="group"
      aria-label={t("process.loop.aria", { name: title, n: size })}
      data-loop={depth}
      className="relative h-full w-full rounded-2xl border-2 border-dashed border-kind-gate/50 bg-kind-gate/[0.04] transition-opacity"
      style={dim ? { opacity: canvas.dimLevel } : undefined}
    >
      <svg aria-hidden className="pointer-events-none absolute inset-0 overflow-visible" width={w} height={h}>
        <defs>
          <marker id={arrowId} viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0 L10 5 L0 10 z" className="fill-kind-gate" />
          </marker>
        </defs>
        <path d={canvas.horizontal ? `M ${w - 22} ${h - 24} Q ${w - 22} ${h - 10} ${w - 36} ${h - 10} L 36 ${h - 10} Q 22 ${h - 10} 22 ${h - 24}` : `M ${x - 14} ${h - 22} Q ${x} ${h - 22} ${x} ${h - 36} L ${x} 36 Q ${x} 22 ${x - 14} 22`} fill="none" strokeWidth={2} className="stroke-kind-gate" markerEnd={`url(#${arrowId})`} />
      </svg>
      {/* zwinięcie na lewej krawędzi pasa (poza kartami i przewodami), nazwa pętli jest na jej karcie */}
      <div className="absolute -left-3 top-3 flex flex-col items-center gap-1">
        <button type="button" aria-label={label} title={label} aria-expanded={!folded} onClick={() => canvas.foldLoop(data.loopId, !folded)} style={{ pointerEvents: "auto" }} className="nopan grid h-6 w-6 place-items-center rounded-full border border-kind-gate/60 bg-surface text-kind-gate shadow-sm hover:text-accent">
          {folded ? <ChevronsUpDown size={13} aria-hidden /> : <ChevronsDownUp size={13} aria-hidden />}
        </button>
        {folded && (
          <span title={t("process.loop.hidden", { n: size })} className="rounded-full border border-kind-gate/60 bg-surface px-1.5 text-[11px] font-semibold text-kind-gate shadow-sm">
            +{size}
          </span>
        )}
      </div>
    </div>
  );
}
export const LoopNode = memo(LoopNodeImpl);

// ---------------------------------------------------------------- start

export type StartNodeData = { trigger: Trigger; issues: string[] };
export type StartCanvasNode = Node<StartNodeData, "start">;

/** Bloczek startowy (wyzwalacz): człowiek z czatu, zdarzenie albo inny proces. Klik otwiera ustawienia startu. */
function StartNodeImpl({ data }: NodeProps<StartCanvasNode>) {
  const t = useT();
  const canvas = useCanvas();
  const { trigger, issues: problems } = data;
  const detail = trigger.kind === "event" ? trigger.event : "";
  const tip = [t("process.start"), detail || t(`process.trigger.${trigger.kind}`)].join(": ");
  return (
    <div className="relative h-full w-full animate-fade-in motion-reduce:animate-none">
      <button
        type="button"
        aria-label={[t("process.trigger.aria", { kind: t(`process.trigger.${trigger.kind}`), detail: detail ? `: ${detail}` : "" }), problems.length ? t("process.step.issues", { count: problems.length }) : ""].filter(Boolean).join(" · ")}
        title={problems.length ? `${tip}\n${problems.join("\n")}` : tip}
        onClick={() => canvas.openStart()}
        style={{ pointerEvents: "auto" }}
        className={cn(
          "nopan grid h-full w-full place-items-center rounded-full border-2 bg-success text-bg shadow-sm",
          "transition-[transform,box-shadow] duration-150 hover:-translate-y-0.5 hover:shadow-glow focus-visible:shadow-glow motion-reduce:transition-none motion-reduce:hover:translate-y-0",
          problems.length ? "border-danger" : "border-success",
        )}
      >
        <Play size={16} aria-hidden fill="currentColor" />
      </button>
      {problems.length > 0 && (
        <span aria-hidden className="pointer-events-none absolute -right-1.5 -top-1.5 z-10 flex h-5 min-w-5 items-center justify-center rounded-full bg-danger px-1 text-xs font-semibold text-bg shadow">
          {problems.length}
        </span>
      )}
    </div>
  );
}
export const StartNode = memo(StartNodeImpl);

// ---------------------------------------------------------------- przewody i „+”

export interface Wire {
  id: string;
  path: string;
  color: string;
  dash?: string;
  label: string;
  labelPos: { x: number; y: number } | null;
  outlined: boolean;
  /** środek strzałki — tu pojawia się kosz po kliknięciu */
  mid?: { x: number; y: number } | null;
  /** strzałkę można usunąć (przejście z definicji, nie przewód startu) */
  removable?: boolean;
  removeLabel?: string;
  /** przewód z definicji: można go kliknąć i wygasić od niego ścieżkę */
  mutable?: boolean;
  /** wygaszony (sam albo przez wygaszoną ścieżkę przed nim) */
  dim?: boolean;
  /** oko widoczne bez klikania w przewód (gałęzie bramki, błędy: tu ścieżki się rozdzielają) */
  eye?: boolean;
  /** opis przewodu „A → B” do nazw przycisków */
  between?: string;
  /** podgląd przebiegu: przerwa między krokami („czekanie …”) */
  time?: string;
  /** podgląd przebiegu: tędy właśnie „leci” wybrana chwila */
  flying?: boolean;
}
export type WiresNodeData = { width: number; height: number; wires: Wire[]; points: (InsertPoint & { aria: string })[] };
export type WiresCanvasNode = Node<WiresNodeData, "wires">;

/** Warstwa przejść (SVG z tras układu) i punktów „+”; nad poolami, pod krokami. */
function WiresNodeImpl({ data }: NodeProps<WiresCanvasNode>) {
  const t = useT();
  const canvas = useCanvas();
  const drag = useDragState();
  const uid = useId().replace(/:/g, "");
  const colors = [...new Set(data.wires.map((w) => w.color))];
  const marker = (c: string) => `${uid}-m${colors.indexOf(c)}`;
  const dragging = drag.phase === "active";
  const theme = CANVAS_THEMES[canvas.style];
  return (
    <div style={{ width: data.width, height: data.height }} className="pointer-events-none relative">
      <svg aria-hidden width={data.width} height={data.height} className="absolute inset-0 overflow-visible">
        <defs>
          {colors.map((c) => (
            <marker key={c} id={marker(c)} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill={c} />
            </marker>
          ))}
        </defs>
        {/* pas pod przewodem (poświata, lawa, woda, ścieżka) */}
        {theme.casing &&
          data.wires.map((w) => !w.dim && <path key={`glow-${w.id}`} d={w.path} fill="none" className="abpm-wire-line" stroke={theme.casing!.color ?? w.color} strokeWidth={theme.casing!.width} strokeLinecap="round" opacity={theme.casing!.opacity} style={{ d: `path("${w.path}")` }} />)}
        {data.wires.map((w) => (
          <path
            key={w.id}
            d={w.path}
            fill="none"
            className="abpm-wire-line"
            stroke={w.color}
            strokeWidth={canvas.pickedWire === w.id ? 3.5 : 2}
            strokeDasharray={w.dash}
            markerEnd={`url(#${marker(w.color)})`}
            data-dim={w.dim ? "" : undefined}
            style={{ d: `path("${w.path}")`, opacity: w.dim ? canvas.dimLevel : undefined }}
          />
        ))}
        {/* podgląd przebiegu: świetlista smuga biegnie przewodem do kroków z wybranej chwili */}
        {data.wires.map((w) => w.flying && <path key={`flight-${w.id}`} data-testid="wire-flight" data-wire={w.id} d={w.path} pathLength={100} fill="none" className="abpm-wire-flight" style={{ d: `path("${w.path}")` }} />)}
        {/* wzór na przewodzie: impulsy płynące od źródła do celu albo nieruchome kamyki */}
        {theme.spark &&
          data.wires.map(
            (w) =>
              !w.dim && (
                <path
                  key={`spark-${w.id}`}
                  d={w.path}
                  fill="none"
                  className={cn("abpm-wire-line", theme.spark!.still ? "abpm-wire-pebbles" : "abpm-wire-spark")}
                  stroke={theme.spark!.color}
                  strokeWidth={theme.spark!.width}
                  style={{ d: `path("${w.path}")`, strokeDasharray: theme.spark!.dash, "--abpm-spark-glow": theme.spark!.halo } as CSSProperties}
                />
              ),
          )}
        {/* szeroki, niewidoczny pas do kliknięcia strzałki */}
        {!dragging &&
          data.wires
            .filter((w) => w.mutable)
            .map((w) => (
              <path
                key={`hit-${w.id}`}
                data-wire={w.id}
                d={w.path}
                fill="none"
                stroke="transparent"
                strokeWidth={14}
                className="nopan cursor-pointer"
                style={{ pointerEvents: "stroke" }}
                onClick={(e) => {
                  e.stopPropagation();
                  canvas.pickWire(canvas.pickedWire === w.id ? null : w.id);
                }}
              />
            ))}
      </svg>
      {data.wires.map(
        (w) =>
          canvas.pickedWire === w.id &&
          w.mid && (
            <span key={`x-${w.id}`} className="absolute z-20 flex -translate-x-1/2 -translate-y-1/2 gap-1.5" style={{ left: w.mid.x, top: w.mid.y }}>
              {w.mutable && <EyeButton wire={w} big />}
              {w.removable && (
                <button
                  type="button"
                  aria-label={w.removeLabel}
                  title={w.removeLabel}
                  onClick={() => canvas.removeEdge(w.id)}
                  className="nopan grid h-7 w-7 place-items-center rounded-full border-2 border-danger bg-surface text-danger shadow-glow hover:bg-danger hover:text-bg"
                  style={{ pointerEvents: "auto" }}
                >
                  <Trash2 size={13} aria-hidden />
                </button>
              )}
            </span>
          ),
      )}
      {data.wires.map((w) => {
        if (canvas.pickedWire === w.id && w.mid) return null;
        const eye = w.eye && w.mutable && !dragging;
        if (!(w.label || w.time || eye) || !(w.labelPos ?? w.mid)) return null;
        const at = (w.labelPos ?? w.mid)!;
        return (
          <span
            key={`l-${w.id}`}
            className={cn("abpm-anim absolute flex max-w-[12.5rem] -translate-x-1/2 -translate-y-1/2 items-center gap-0.5", eye && "z-10")}
            style={{ left: at.x, top: at.y }}
          >
            {w.label && (
              <span
                aria-hidden
                data-dim={w.dim ? "" : undefined}
                className="min-w-0 truncate rounded border bg-surface px-1.5 py-0.5 text-[11px] leading-tight text-text"
                style={{ borderColor: w.outlined ? w.color : "rgb(var(--border))", borderWidth: w.outlined ? 2 : 1, opacity: w.dim ? canvas.dimLevel : undefined }}
              >
                {w.label}
              </span>
            )}
            {w.time && (
              <span data-testid="wire-time" className="flex shrink-0 items-center gap-0.5 whitespace-nowrap rounded-full border border-dashed border-muted bg-surface px-1.5 text-[11px] leading-4 tabular-nums text-muted">
                <Hourglass size={10} aria-hidden />
                {w.time}
              </span>
            )}
            {eye && <EyeButton wire={w} />}
          </span>
        );
      })}
      {data.points.map((p) => {
        // punkty „zmień tor” istnieją tylko podczas przeciągania kroku; niedostępne punkty znikają (bez martwych kropek)
        if (dragging ? !drag.points.has(p.key) : !!p.move) return null;
        const valid = dragging && drag.points.has(p.key);
        const hot = dragging && drag.target === p.key;
        const hotOk = hot && !!drag.verdict?.ok;
        const open = canvas.picked === p.key;
        return (
          <button
            key={p.key}
            type="button"
            data-point={p.key}
            data-drop-state={dragging ? (hot ? (hotOk ? "hot" : "denied") : valid ? "valid" : "off") : undefined}
            aria-label={p.aria}
            title={p.aria}
            aria-expanded={open}
            onClick={() => canvas.pick(p)}
            className={cn(
              "nopan abpm-anim group absolute flex -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border focus-visible:opacity-100",
              !dragging && !open && "h-[22px] w-[22px] border-transparent bg-transparent text-muted opacity-70 hover:h-[26px] hover:w-[26px] hover:border-accent hover:bg-surface hover:text-accent hover:opacity-100",
              !dragging && open && "h-[28px] w-[28px] border-accent bg-accent text-bg shadow-glow",
              valid && !hot && "h-[28px] w-[28px] border-accent/70 bg-accent/10 text-accent motion-safe:animate-pulse",
              hotOk && "z-10 h-[36px] w-[36px] scale-110 border-accent bg-accent text-bg shadow-glow",
              hot && !hotOk && "h-[28px] w-[28px] border-danger bg-surface text-danger",
              dragging && !valid && !hot && "h-[12px] w-[12px] border-dashed border-field bg-surface opacity-40",
            )}
            style={{ left: p.x, top: p.y, pointerEvents: "auto" }}
          >
            {!dragging && !open && <span aria-hidden className="h-2 w-2 rounded-full bg-field group-hover:hidden group-focus-visible:hidden" />}
            {(open || valid || hot || !dragging) && <Plus size={hotOk ? 18 : 14} aria-hidden className={cn(!dragging && !open && "hidden group-hover:block group-focus-visible:block")} />}
            {hot && (
              <span aria-hidden className={cn("pointer-events-none absolute left-full top-1/2 ml-2 -translate-y-1/2 whitespace-nowrap rounded-md border bg-surface px-2 py-0.5 text-xs font-semibold shadow", hotOk ? "border-accent text-accent" : "border-danger text-danger")}>
                {hotOk ? t("process.drag.here") : t("process.drag.unavailable")}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
export const WiresNode = memo(WiresNodeImpl);

/** Oko na przewodzie: przygasza ścieżkę od niego albo ją odsłania (pełny kontrast także na wygaszonym przewodzie). */
function EyeButton({ wire, big = false }: { wire: Wire; big?: boolean }) {
  const t = useT();
  const canvas = useCanvas();
  const label = t(wire.dim ? "process.mute.show" : "process.mute.hide", { path: wire.between ?? "" });
  const Icon = wire.dim ? Eye : EyeOff;
  return (
    <button
      type="button"
      data-eye={wire.id}
      aria-label={label}
      title={label}
      aria-pressed={!!wire.dim}
      onClick={(e) => {
        e.stopPropagation();
        canvas.toggleMute(wire.id);
      }}
      className={cn(
        "nopan grid shrink-0 place-items-center rounded-full border bg-surface text-muted shadow-sm hover:border-accent hover:text-accent focus-visible:border-accent",
        big ? "h-7 w-7 border-2 border-field shadow-glow" : "h-5 w-5 border-field",
        wire.dim && "border-accent text-accent",
      )}
      style={{ pointerEvents: "auto" }}
    >
      <Icon size={big ? 14 : 11} aria-hidden />
    </button>
  );
}

// ---------------------------------------------------------------- duch przy kursorze

/** „Duch” przeciąganego kroku przy kursorze (poza drzewem dostępności — komunikaty idą przez `role=status`). */
export function DragLayer() {
  const t = useT();
  const drag = useDragState();
  const pos = useDragPos();
  const style = useCanvasStyle();
  if (drag.phase !== "active" || !drag.payload) return null;
  const Icon = KIND_ICONS[drag.payload.step];
  const denied = !!drag.target && !drag.verdict?.ok;
  const flip = pos.x + 14 + 288 > window.innerWidth;
  return createPortal(
    <div
      aria-hidden
      data-testid="drag-ghost"
      data-canvas-style={style}
      className="pointer-events-none fixed left-0 top-0 z-[2200] max-w-[18rem]"
      style={{ transform: `translate(${Math.round(pos.x)}px, ${Math.round(pos.y + 14)}px) translateX(${flip ? "calc(-100% - 14px)" : "14px"})` }}
    >
      <div className={cn("flex items-center gap-2 rounded-xl border bg-surface px-3 py-2 text-sm font-semibold shadow-glow motion-safe:animate-fade-in", denied ? "border-danger text-danger" : drag.target ? "border-accent text-text" : "border-field text-text")}>
        <span aria-hidden data-strip="" className={cn("h-6 w-1 rounded-full", KIND_STRIP[drag.payload.step])} />
        {denied ? <Ban size={16} className="shrink-0" /> : <Icon size={16} className={cn("shrink-0", KIND_TEXT[drag.payload.step])} />}
        <span className="min-w-0 truncate">{drag.payload.label}</span>
      </div>
      <div className={cn("mt-1 flex items-start gap-1.5 rounded-md border bg-surface px-2 py-1 text-xs", drag.verdict ? (denied ? "border-danger/70 text-danger" : "border-accent/70 text-accent") : "border-field text-muted")}>
        {denied ? <Ban size={12} className="mt-0.5 shrink-0" /> : <MapPin size={12} className="mt-0.5 shrink-0" />}
        <span className="min-w-0 break-words">{drag.verdict?.text ?? t("process.drag.find")}</span>
      </div>
    </div>,
    document.body,
  );
}
