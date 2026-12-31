// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Flag, GripVertical, Plus, Play, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { flowDnd, useFlowDrag, type FlowDrag, type FlowPayload } from "./flowDnd";
import { KIND_ICON, StepFields, type DraftStep } from "./StepEditor";
import { SCREENS, type MenuOption, type StepKind } from "./model";

const KINDS: StepKind[] = ["create", "verify", "talk", "present"];
const STRIP: Record<StepKind, string> = { create: "bg-emerald-500", verify: "bg-amber-500", talk: "bg-sky-500", present: "bg-violet-500" };
const TEXT: Record<StepKind, string> = { create: "text-emerald-500", verify: "text-amber-500", talk: "text-sky-500", present: "text-violet-500" };

/** Wskazówka pod nazwą bloczka: to, co krok wskazuje. */
function summary(s: DraftStep, menus: MenuOption[], t: (k: string) => string): string {
  if (s.kind === "talk") return s.agent_name;
  if (s.kind === "present") {
    const target = menus.find((m) => m.key === s.menu);
    const screen = SCREENS.find((x) => x.route === (target?.route ?? s.route));
    return [screen ? t(screen.labelKey) : "", s.item_name].filter(Boolean).join(": ");
  }
  const menu = menus.find((m) => m.key === s.menu);
  const label = menu ? t(menu.label_key) : "";
  if (s.on_record) return [label, s.item_name, s.record_name].filter(Boolean).join(": ");
  return s.kind === "verify" && s.item_name ? `${label}: ${s.item_name}` : label;
}

const incomplete = (s: DraftStep) => !s.title.trim() || (s.kind === "present" && !s.text.replace(/<[^>]*>/g, "").trim()) || (s.kind !== "talk" && s.kind !== "present" && !s.menu) || ((s.kind === "verify" || s.on_record) && !s.item_id) || (s.kind === "verify" && s.on_record && !s.record_id) || (s.kind === "talk" && !s.agent_id);

function Wire() {
  return (
    <div aria-hidden className="flex flex-col items-center">
      <span className="h-3 w-px bg-border" />
    </div>
  );
}

/** Miejsce, które robi się na bloczek z palety. */
const GAP = 72;

/** O ile przesunąć bloczek `i`, żeby pokazać wynik upuszczenia (upuszczenie z palety: `from` = -1). */
function offset(drag: FlowDrag | null, from: number, i: number): number {
  if (!drag || drag.target === null) return 0;
  const to = drag.target;
  if (drag.payload.from === "palette") return i >= to ? GAP : 0;
  const height = (a: number, b: number) => drag.units.slice(a, b).reduce((sum, u) => sum + u.height, 0);
  if (to > from + 1) return i === from ? height(from + 1, to) : i > from && i < to ? -height(from, from + 1) : 0;
  if (to < from) return i === from ? -height(to, from) : i >= to && i < from ? height(from, from + 1) : 0;
  return 0;
}

const SLIDE = "transition-transform duration-200 ease-out motion-reduce:transition-none";

/** Punkt „+” między krokami: klik otwiera wybór rodzaju. */
function Slot({ onAdd }: { onAdd: (kind: StepKind) => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("pointerdown", close);
    return () => window.removeEventListener("pointerdown", close);
  }, [open]);
  return (
    <div ref={ref} className="relative flex flex-col items-center">
      <Wire />
      <button
        type="button"
        aria-label={t("guides.flow.insert")}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="grid h-6 w-6 place-items-center rounded-full border border-field bg-surface text-muted hover:border-accent hover:text-accent"
      >
        <Plus size={14} aria-hidden />
      </button>
      <Wire />
      {open && (
        <div role="menu" className="absolute left-1/2 top-9 z-20 w-48 -translate-x-1/2 rounded-lg border border-border bg-surface p-1 shadow-xl">
          {KINDS.map((kind) => {
            const Icon = KIND_ICON[kind];
            return (
              <button
                key={kind}
                type="button"
                role="menuitem"
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-sm hover:bg-raised"
                onClick={() => {
                  setOpen(false);
                  onAdd(kind);
                }}
              >
                <Icon size={14} aria-hidden className={TEXT[kind]} />
                {t(`guides.kind.${kind}`)}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

/**
 * Schemat przewodnika jak edytor procesu: paleta rodzajów kroków (klik dopisuje, przeciągnięcie wstawia na „+”),
 * bloczki połączone przewodami, zmiana kolejności przeciąganiem (bloczki rozsuwają się i robią miejsce), pola kroku rozwijają się pod bloczkiem.
 */
export function GuideFlow({ guideId, steps, menus, onChange, newUid }: { guideId?: string; steps: DraftStep[]; menus: MenuOption[]; onChange: (next: DraftStep[]) => void; newUid: (kind: StepKind) => DraftStep }) {
  const t = useT();
  const [open, setOpen] = useState<string | null>(null);
  const drag = useFlowDrag();
  const stepsRef = useRef(steps);
  stepsRef.current = steps;

  const arm = (e: ReactPointerEvent, s: DraftStep) => flowDnd.arm(e, { from: "step", uid: s.uid, kind: s.kind, label: s.title || t(`guides.kind.${s.kind}`) });
  const insert = (kind: StepKind, at: number) => {
    const made = newUid(kind);
    const next = [...stepsRef.current];
    next.splice(at, 0, made);
    onChange(next);
    setOpen(made.uid);
  };
  const moveTo = (uid: string, slot: number) => {
    const all = stepsRef.current;
    const from = all.findIndex((s) => s.uid === uid);
    if (from < 0 || slot === from || slot === from + 1) return;
    const next = [...all];
    const [item] = next.splice(from, 1);
    if (item) next.splice(slot > from ? slot - 1 : slot, 0, item);
    onChange(next);
  };
  useEffect(() => {
    flowDnd.setHandler((payload: FlowPayload, slot: number) => (payload.from === "palette" ? insert(payload.kind, slot) : moveTo(payload.uid, slot)));
  });
  const dragged = drag?.payload.from === "step" ? drag.payload.uid : null;
  const from = steps.findIndex((s) => s.uid === dragged);
  const shifted = (i: number) => {
    const y = offset(drag, from, i);
    return y ? { transform: `translateY(${y}px)` } : undefined;
  };
  // miejsce na nowy bloczek z palety: tam, gdzie zaczynał się bloczek, który się odsuwa
  const gapTop = drag?.payload.from === "palette" && drag.target !== null ? (drag.units[drag.target]?.top ?? drag.end) : null;
  /** numer kroku po upuszczeniu w tym miejscu, żeby numeracja przesuwała się razem z bloczkami */
  const number = (i: number) => {
    const to = drag?.target ?? null;
    if (to === null) return i + 1;
    if (drag?.payload.from === "palette") return i >= to ? i + 2 : i + 1;
    const landed = to > from ? to - 1 : to;
    if (i === from) return landed + 1;
    const rest = i > from ? i - 1 : i;
    return (rest >= landed ? rest + 1 : rest) + 1;
  };
  const shift = (i: number, by: -1 | 1) => {
    const next = [...steps];
    const [item] = next.splice(i, 1);
    if (item) next.splice(i + by, 0, item);
    onChange(next);
  };

  return (
    <div className="space-y-4">
      <div role="toolbar" aria-label={t("guides.flow.palette")} className="flex flex-wrap gap-2">
        {KINDS.map((kind) => {
          const Icon = KIND_ICON[kind];
          return (
            <button
              key={kind}
              type="button"
              aria-label={t("guides.flow.add", { kind: t(`guides.kind.${kind}`) })}
              title={t("guides.flow.hint")}
              disabled={steps.length >= 50}
              onClick={() => insert(kind, steps.length)}
              onPointerDown={(e) => flowDnd.arm(e, { from: "palette", kind, label: t(`guides.kind.${kind}`) })}
              style={{ touchAction: "none" }}
              className="relative flex min-w-44 select-none items-center gap-2 overflow-hidden rounded-lg border border-field bg-gradient-to-b from-raised to-surface py-2 pl-3.5 pr-3 text-left text-sm hover:-translate-y-0.5 hover:border-accent hover:shadow-glow disabled:opacity-40 enabled:cursor-grab"
            >
              <span aria-hidden className={cn("absolute inset-y-0 left-0 w-1", STRIP[kind])} />
              <Icon size={16} aria-hidden className={TEXT[kind]} />
              <span>
                <span className="block font-medium">{t(`guides.kind.${kind}`)}</span>
                <span className="block text-[10px] leading-tight text-muted">{t(`guides.flow.who.${kind}`)}</span>
              </span>
            </button>
          );
        })}
      </div>

      <div data-flow className="relative mx-auto flex w-full max-w-3xl flex-col items-stretch" style={gapTop !== null ? { paddingBottom: GAP } : undefined}>
        {gapTop !== null && (
          <div className="pointer-events-none absolute inset-x-0 grid place-items-center rounded-lg border-2 border-dashed border-accent bg-accent/10 text-xs font-medium text-accent transition-[top] duration-200 motion-reduce:transition-none" style={{ top: gapTop, height: GAP - 10 }}>
            {t("guides.flow.drop")}
          </div>
        )}
        <div className="mx-auto flex items-center gap-1.5 rounded-full border border-field bg-surface px-3 py-1 text-xs font-medium text-muted">
          <Play size={12} aria-hidden />
          {t("guides.flow.start")}
        </div>
        <Slot onAdd={(k) => insert(k, 0)} />
        {steps.map((s, i) => {
          const Icon = KIND_ICON[s.kind];
          // na czas przeciągania kroki są zwinięte, żeby łatwo było trafić
          const expanded = open === s.uid && !drag;
          const bad = incomplete(s);
          return (
            <div key={s.uid} data-step className={cn("flex flex-col items-stretch", drag && SLIDE, s.uid === dragged && "relative z-10")} style={shifted(i)}>
              <div className={cn("relative overflow-hidden rounded-lg border bg-surface shadow-sm", expanded ? "border-accent" : bad ? "border-danger/60" : "border-field", s.uid === dragged && "border-dashed border-accent opacity-60")}>
                <span aria-hidden className={cn("absolute inset-y-0 left-0 w-1", STRIP[s.kind])} />
                <div className="flex items-center gap-1 py-2 pl-3 pr-2">
                  <span
                    role="presentation"
                    title={t("guides.flow.drag")}
                    onPointerDown={(e) => arm(e, s)}
                    style={{ touchAction: "none" }}
                    className="cursor-grab select-none rounded p-1 text-muted hover:text-text"
                  >
                    <GripVertical size={14} aria-hidden />
                  </span>
                  <button type="button" aria-expanded={expanded} onClick={() => setOpen(expanded ? null : s.uid)} onPointerDown={(e) => e.pointerType !== "touch" && arm(e, s)} className="flex min-w-0 flex-1 cursor-grab select-none items-center gap-2 text-left">
                    <Icon size={16} aria-hidden className={cn("shrink-0", TEXT[s.kind])} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[11px] font-semibold uppercase tracking-wide text-muted">{`${number(i)}. ${t(`guides.kind.${s.kind}`)}`}</span>
                      <span className="block truncate text-sm font-medium">{s.title || t("guides.flow.untitled")}</span>
                      {summary(s, menus, t) && <span className="block truncate text-xs text-muted">{summary(s, menus, t)}</span>}
                    </span>
                    {dragged === s.uid && drag?.target !== null && <span className="shrink-0 text-xs text-accent">{t("guides.flow.drop")}</span>}
                    {expanded ? <ChevronDown size={14} aria-hidden className="text-muted" /> : <ChevronRight size={14} aria-hidden className="text-muted" />}
                  </button>
                  <button type="button" className="rounded p-1 text-muted hover:bg-raised hover:text-text disabled:opacity-30" aria-label={t("guides.step.up")} title={t("guides.step.up")} disabled={i === 0} onClick={() => shift(i, -1)}>
                    <ArrowUp size={14} aria-hidden />
                  </button>
                  <button type="button" className="rounded p-1 text-muted hover:bg-raised hover:text-text disabled:opacity-30" aria-label={t("guides.step.down")} title={t("guides.step.down")} disabled={i === steps.length - 1} onClick={() => shift(i, 1)}>
                    <ArrowDown size={14} aria-hidden />
                  </button>
                  <button
                    type="button"
                    className="rounded p-1 text-muted hover:bg-raised hover:text-text"
                    aria-label={`${t("guides.step.remove")}: ${s.title || i + 1}`}
                    title={t("guides.step.remove")}
                    onClick={() => onChange(steps.filter((x) => x.uid !== s.uid))}
                  >
                    <Trash2 size={14} aria-hidden />
                  </button>
                </div>
                {expanded && (
                  <div className="border-t border-border p-4">
                    <StepFields guideId={guideId} step={s} menus={menus} onChange={(next) => onChange(steps.map((x) => (x.uid === s.uid ? next : x)))} />
                  </div>
                )}
              </div>
              <Slot onAdd={(k) => insert(k, i + 1)} />
            </div>
          );
        })}
        <div data-flow-end className={cn("mx-auto flex items-center gap-1.5 rounded-full border border-field bg-surface px-3 py-1 text-xs font-medium text-muted", drag && SLIDE)} style={gapTop !== null ? { transform: `translateY(${GAP}px)` } : undefined}>
          <Flag size={12} aria-hidden />
          {t("guides.flow.end")}
        </div>
      </div>

      {drag && (
        <div aria-hidden className="pointer-events-none fixed z-50 -translate-x-1/2 -translate-y-1/2 -rotate-2 rounded-md border border-accent bg-surface px-3 py-1.5 text-sm font-medium shadow-glow" style={{ left: drag.x, top: drag.y }}>
          {drag.payload.label}
        </div>
      )}
    </div>
  );
}
