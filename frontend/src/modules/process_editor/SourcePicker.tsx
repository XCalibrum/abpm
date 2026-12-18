// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronRight, Flag, PenLine, Play, Workflow, Wrench } from "lucide-react";
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Button, FullScreenView } from "@/modules/design_system";
import { allFields, FormPickPreview, PathTree, useStepSamples, type Form, type FormField, type FormSection, isInput } from "@/modules/forms";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { pickSpec, reachableBefore } from "./reachable";
import type { ObjectItem } from "./ObjectStepFields";
import { KIND_ICONS } from "./nodes";
import { ProcessCanvas } from "./ProcessCanvas";
import type { ProcessDetail, ProcessSpec, Step } from "./processApi";
import { describeSource, parseExpr, toExpr, type SourcePick } from "./sourceExpr";

/** Proces i krok, którego wartości wybieramy (dostarcza formularz kroku), oraz ścieżka do breadcrumbu. */
export interface SourceScope {
  process: ProcessDetail;
  stepId: string;
  crumbs: string[];
}

const SourceContext = createContext<SourceScope | null>(null);
export const SourceScopeProvider = SourceContext.Provider;
export const useSourceScope = (): SourceScope | null => useContext(SourceContext);

/** Wybór w trybie formularza: poza wyrażeniami także części wyniku kroku (odnośnik, plik, tabela). */
export type PickedSource = SourcePick | { kind: "part"; step: string; part: "summary" | "link" | "file" | "table" };

/** Kroki bez danych do wzięcia (rozgałęzienie, oczekiwanie, koniec). */
const NO_DATA: ReadonlySet<Step["kind"]> = new Set(["gate", "wait", "end", "loop_end"]);
const START = "__start";
const MIN_SPLIT = 25;
const MAX_SPLIT = 80;
const clampSplit = (v: number) => Math.min(MAX_SPLIT, Math.max(MIN_SPLIT, v));
/** Pola formularza dające listę wierszy (źródło dla tabeli). */
const LIST_FIELDS: ReadonlySet<string> = new Set(["table", "multi", "json"]);
/** Dla tabeli wolno wybrać tylko listę: pojedynczej wartości nie da się rozbić na wiersze. */
const listOnly = (formType?: string) =>
  formType === "table" ? { value: (v: unknown) => Array.isArray(v), field: (f: { type: string }) => LIST_FIELDS.has(f.type) } : null;

function Option({ label, detail, pressed, onClick }: { label: string; detail?: string; pressed: boolean; onClick: () => void }) {
  return (
    <li>
      <button type="button" aria-pressed={pressed} onClick={onClick} className="w-full rounded-md px-2 py-1.5 text-left text-sm hover:bg-raised aria-pressed:bg-accent/10 aria-pressed:text-accent">
        {label}
        {detail && <span className="ml-2 text-xs text-muted">{detail}</span>}
      </button>
    </li>
  );
}

/** Co daje krok: cały wynik, pola formularza, dane agenta i odpowiedzi narzędzi z próbki (drzewa do kliknięcia). */
function StepOffer({ process, step, value, mode, formType, onPick }: { process: ProcessDetail; step: Step; value: PickedSource | null; mode: "expr" | "form"; formType?: string; onPick: (p: PickedSource) => void }) {
  const t = useT();
  const samples = useStepSamples(process.id, step.id);
  const shape = useShapeSample(process.spec, step);
  const data = samples?.data ?? shape;
  const same = (p: PickedSource | null): p is PickedSource => !!p && "step" in p && p.step === step.id;
  const cur = same(value) ? value : null;
  const fields = step.form ? allFields(step.form).filter((f) => f.key && isInput(f)) : [];
  const saved = useSavedRecordForm(step);
  const wholeLabel = step.kind === "object_read" ? t("src.records") : t("src.whole_result");
  const only = listOnly(formType);
  const parts: { part: "summary" | "link" | "file" | "table"; label: string }[] =
    mode !== "form" ? [] : only ? [{ part: "table", label: t("form.source.part.table") }] : [{ part: "summary", label: wholeLabel }, { part: "link", label: t("form.source.part.link") }, { part: "file", label: t("form.source.part.file") }];
  const hasSample = (data !== null && data !== undefined) || (samples?.tools.length ?? 0) > 0;
  return (
    <div className="space-y-4" data-testid="step-offer">
      <section aria-label={t("src.result")}>
        <p className="mb-1 text-xs font-medium text-muted">{t("src.result")}</p>
        <ul className="rounded-md border border-border p-1">
          {mode === "expr" ? (
            <Option label={wholeLabel} pressed={cur?.kind === "result"} onClick={() => onPick({ kind: "result", step: step.id })} />
          ) : (
            parts.map((p) => <Option key={p.part} label={p.label} pressed={(cur?.kind === "part" && cur.part === p.part) || (p.part === "summary" && cur?.kind === "result")} onClick={() => onPick({ kind: "part", step: step.id, part: p.part })} />)
          )}
        </ul>
      </section>
      {fields.length > 0 && step.form && (
        <section aria-label={t("src.form_fields")}>
          <p className="mb-1 text-xs font-medium text-muted">{t("src.form_fields")}</p>
          <FormPickPreview form={step.form} label={t("src.form_fields")} allow={only?.field} picked={cur?.kind === "field" ? cur.key : null} onPick={(f) => onPick({ kind: "field", step: step.id, key: f.key })} />
        </section>
      )}
      {saved && (
        <section aria-label={t("src.saved_record")}>
          <p className="mb-1 text-xs font-medium text-muted">{t("src.saved_record")}</p>
          <FormPickPreview form={saved} label={t("src.saved_record")} allow={only?.field} picked={cur?.kind === "field" ? cur.key : null} onPick={(f) => onPick({ kind: "field", step: step.id, key: f.key })} />
        </section>
      )}
      {data !== null && data !== undefined && (
        <section aria-label={t(step.kind === "loop" ? "src.loop_data" : step.kind === "task" ? "src.agent_data" : "src.step_data")}>
          <p className="mb-1 text-xs font-medium text-muted">{t(step.kind === "loop" ? "src.loop_data" : step.kind === "task" ? "src.agent_data" : "src.step_data")}</p>
          <PathTree fill label={t(step.kind === "loop" ? "src.loop_data" : step.kind === "task" ? "src.agent_data" : "src.step_data")} allow={only?.value} sample={data} picked={cur?.kind === "data" ? cur.path : ""} onPick={(path) => onPick({ kind: "data", step: step.id, path })} />
        </section>
      )}
      {samples?.tools.map((tool, i) => {
        const name = t("src.tool", { name: tool.operation });
        const mine = cur?.kind === "tool" && cur.operation === tool.operation;
        return (
          <details key={tool.operation} open={mine || (i === 0 && cur?.kind !== "tool")} aria-label={name} className="group rounded-md border border-border bg-surface open:shadow-sm">
            <summary className="flex cursor-pointer list-none items-center gap-2 rounded-md px-2 py-1.5 text-xs font-medium hover:bg-raised [&::-webkit-details-marker]:hidden">
              <ChevronRight size={14} aria-hidden className="shrink-0 text-muted transition-transform group-open:rotate-90" />
              <Wrench size={13} aria-hidden className="shrink-0 text-accent" />
              <span className="min-w-0 flex-1 truncate">{name}</span>
              {mine && <span className="shrink-0 rounded-full bg-accent/10 px-1.5 text-[10px] text-accent">{t("tree.picked")}</span>}
            </summary>
            <div className="p-1.5 pt-0">
              <PathTree fill label={name} allow={only?.value} sample={tool.response} picked={mine ? cur.path : ""} onPick={(path) => onPick({ kind: "tool", step: step.id, operation: tool.operation, path })} />
            </div>
          </details>
        );
      })}
      {!hasSample && fields.length === 0 && step.kind === "task" && <p className="text-xs text-muted">{t("form.source.no_sample")}</p>}
    </div>
  );
}

/** Krok odczytu, z którego pętla bierze listę (`data:<krok>.rekordy`), żeby pokazać pola elementu. */
function readStepOf(spec: ProcessSpec, step: Step): Step | undefined {
  if (step.kind === "object_read") return step;
  const m = step.kind === "loop" && step.loop_mode !== "count" ? /^(?:data|step):([a-z][a-z0-9_]*)/.exec(step.loop_items ?? "") : null;
  return m ? spec.steps.find((s) => s.id === m[1] && s.kind === "object_read") : undefined;
}

/**
 * Dane, które krok daje zawsze, także bez próbki z przebiegu: odczyt obiektu (`rekordy` z polami obiektu, `liczba`)
 * i pętla (bieżący `element`, numer przejścia i liczniki zgodnych). `null` = krok nie ma takich danych.
 */
function useShapeSample(spec: ProcessSpec, step: Step): unknown {
  const objectId = readStepOf(spec, step)?.object_id ?? "";
  const [keys, setKeys] = useState<string[]>([]);
  useEffect(() => {
    if (!objectId) return setKeys([]);
    let live = true;
    api<ObjectItem>(`/objects/${objectId}`).then(
      (o) => live && setKeys((o.fields ?? []).map((f) => f.key)),
      () => live && setKeys([]),
    );
    return () => {
      live = false;
    };
  }, [objectId]);
  if (step.kind !== "object_read" && step.kind !== "loop") return null;
  const row: Record<string, string> = Object.fromEntries([...keys, "id"].map((k) => [k, ""]));
  if (step.kind === "object_read") return { rekordy: [row], liczba: 0 };
  return { element: step.loop_mode === "count" ? 1 : row, numer: 1, indeks: 0, liczba: 0, zgodne: 0, niezgodne: 0, procent: 0, wyniki: [] };
}

/**
 * Rekord zapisany krokiem „Zapisz do obiektu” jako formularz w układzie obiektu (sekcje i kolumny jak w formularzu
 * rekordu), tylko pola, które krok wypełnia. `null` = krok nie zapisuje obiektu albo nie ma pól.
 */
function useSavedRecordForm(step: Step): Form | null {
  const [object, setObject] = useState<ObjectItem | null>(null);
  const objectId = step.kind === "object_save" ? (step.object_id ?? "") : "";
  useEffect(() => {
    if (!objectId) return setObject(null);
    let live = true;
    api<ObjectItem>(`/objects/${objectId}`).then(
      (o) => live && setObject(o),
      () => live && setObject(null),
    );
    return () => {
      live = false;
    };
  }, [objectId]);
  const mapped = Object.keys(step.record_map ?? {});
  return useMemo(() => {
    if (!object) return null;
    const keep = new Set(mapped);
    const fields = (object.fields ?? []).filter((f) => !keep.size || keep.has(f.key));
    if (!fields.length) return null;
    const sections: FormSection[] = [];
    const add = (title: string, columns?: number) => {
      if (!sections.some((s) => s.title === title)) sections.push({ title, columns: Math.min(4, Math.max(1, columns ?? 1)) as FormSection["columns"], fields: [] });
    };
    for (const s of object.sections ?? []) add(s.title, s.columns);
    for (const f of fields) if (f.section) add(f.section);
    if (fields.some((f) => !f.section)) add("");
    for (const f of fields) sections.find((s) => s.title === (f.section ?? ""))?.fields.push({ key: f.key, label: f.label, type: f.type as FormField["type"], required: !!f.required, help: "", options: [] });
    return { sections: sections.filter((s) => s.fields.length) };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- klucze mapowania jako tekst
  }, [object, mapped.join("|")]);
}

/** Dane startowe: parametry procesu i dane zdarzenia z próbki. */
function StartOffer({ process, value, formType, onPick }: { process: ProcessDetail; value: PickedSource | null; formType?: string; onPick: (p: PickedSource) => void }) {
  const t = useT();
  const only = listOnly(formType);
  const samples = useStepSamples(process.id, "_");
  // bez przebiegu: przykładowe żądanie usługi, która publikuje zdarzenie startu
  const event = process.spec.trigger?.kind === "event" ? (process.spec.trigger.event ?? "") : "";
  const [example, setExample] = useState<unknown>(null);
  useEffect(() => {
    if (!event || (samples && samples.event != null)) return setExample(null);
    let live = true;
    api<{ payload: unknown }>(`/trigger-services/event-sample?event=${encodeURIComponent(event)}`).then(
      (r) => live && setExample(r.payload),
      () => live && setExample(null),
    );
    return () => {
      live = false;
    };
  }, [event, samples]);
  const params = process.spec.inputs ? allFields(process.spec.inputs).filter((f) => f.key && isInput(f) && (!only || only.field(f))) : [];
  const path = value?.kind === "input" ? value.path : "";
  return (
    <div className="space-y-4" data-testid="step-offer">
      {params.length > 0 && (
        <section aria-label={t("src.params")}>
          <p className="mb-1 text-xs font-medium text-muted">{t("src.params")}</p>
          <ul className="rounded-md border border-border p-1">
            {params.map((f) => (
              <Option key={f.key} label={f.label} pressed={path === f.key} onClick={() => onPick({ kind: "input", path: f.key })} />
            ))}
          </ul>
        </section>
      )}
      <section aria-label={t("src.event")}>
        <p className="mb-1 text-xs font-medium text-muted">{t("src.event")}</p>
        <PathTree label={t("src.event")} allow={only?.value} sample={samples?.event ?? example} picked={path} onPick={(p) => onPick({ kind: "input", path: p })} />
      </section>
    </div>
  );
}

/**
 * Wybór źródła wartości ze schematu procesu (podwidok „Proces > Krok > Pole > Źródło”). U góry schemat tylko do odczytu:
 * klikalne są wyłącznie kroki poprzedzające edytowany krok (reszta wygaszona) i start. Pod schematem to, co daje
 * kliknięty krok, jako lista i drzewa do kliknięcia. Obok stała wartość i kolumna wiersza (gdy krok zapisuje wiersze).
 * Na telefonie schemat zastępuje pionowa lista kroków poprzedzających.
 */
export function SourcePicker({
  open,
  onClose,
  label,
  value,
  onPick,
  onClear,
  mode = "expr",
  formType,
  rows,
}: {
  open: boolean;
  onClose: () => void;
  /** pole, którego wartość wybieramy (breadcrumb) */
  label: string;
  value: PickedSource | null;
  onPick: (p: PickedSource) => void;
  onClear?: () => void;
  mode?: "expr" | "form";
  formType?: string;
  /** kolumny wierszy, gdy krok zapisuje rekord dla każdego wiersza tabeli */
  rows?: { key: string; label: string }[];
}) {
  const t = useT();
  const scope = useSourceScope();
  const wide = useMediaQuery("(min-width: 768px)");
  const spec = scope?.process.spec;
  // tylko kroki na drodze od startu do bloku: kroki za nim i inne gałęzie znikają ze schematu
  const before = useMemo(() => (spec && scope ? reachableBefore(spec, scope.stepId) : new Set<string>()), [spec, scope]);
  const shown = useMemo(() => (spec && scope ? pickSpec(spec, scope.stepId, before) : spec), [spec, scope, before]);
  const selectable = useMemo(() => new Set(spec?.steps.filter((s) => before.has(s.id) && !NO_DATA.has(s.kind)).map((s) => s.id) ?? []), [spec, before]);
  const initial = value && "step" in value && selectable.has(value.step) ? value.step : value?.kind === "input" ? START : null;
  const [sel, setSel] = useState<string | null>(initial);
  const [split, setSplit] = useState(60);
  const box = useRef<HTMLDivElement>(null);
  const offer = useRef<HTMLDivElement>(null);
  // edycja istniejącego źródła: przewiń do wybranego elementu i mignij nim (próbki i obiekt dochodzą z API, więc czekamy)
  useEffect(() => {
    if (!open || !initial) return;
    let done = false;
    let obs: MutationObserver | undefined;
    const find = () => {
      const el = offer.current?.querySelector<HTMLElement>('[data-testid="step-offer"] [aria-pressed="true"]');
      if (!el || done) return;
      done = true;
      obs?.disconnect();
      el.scrollIntoView?.({ block: "center" });
      el.classList.add("animate-pick-flash");
      window.setTimeout(() => el.classList.remove("animate-pick-flash"), 3400);
    };
    const start = window.setTimeout(() => {
      find();
      if (done || !offer.current) return;
      obs = new MutationObserver(find);
      obs.observe(offer.current, { childList: true, subtree: true });
    }, 0);
    const stop = window.setTimeout(() => obs?.disconnect(), 5000);
    return () => {
      done = true;
      window.clearTimeout(start);
      window.clearTimeout(stop);
      obs?.disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- tylko przy otwarciu
  }, [open]);
  const startResize = (e: React.PointerEvent<HTMLButtonElement>) => {
    const el = box.current;
    if (!el) return;
    e.preventDefault();
    const rect = el.getBoundingClientRect();
    const move = (ev: PointerEvent) => setSplit(clampSplit(((ev.clientX - rect.left) / rect.width) * 100));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  if (!scope || !spec) return null;
  const step = sel && sel !== START ? spec.steps.find((s) => s.id === sel) : undefined;
  const list = spec.steps.filter((s) => selectable.has(s.id));
  return (
    <FullScreenView
      open={open}
      onOpenChange={(o) => !o && onClose()}
      crumbs={[...scope.crumbs, label, t("src.title")]}
      actions={onClear && <Button variant="ghost" onClick={onClear}>{t("obj.step.clear")}</Button>}
    >
      <div className={wide ? "flex h-full min-h-[24rem] flex-col gap-4" : "space-y-4"}>
        {rows && (
          <section aria-label={t("obj.step.src_row")} className="shrink-0">
            <p className="mb-1 text-xs font-medium text-muted">{t("obj.step.src_row")}</p>
            {rows.length === 0 ? (
              <p className="text-xs text-muted">{t("src.no_columns")}</p>
            ) : (
              <ul className="flex flex-wrap gap-1.5">
                {rows.map((c) => (
                  <li key={c.key}>
                    <button type="button" aria-pressed={value?.kind === "row" && value.column === c.key} onClick={() => onPick({ kind: "row", column: c.key })} className="rounded-full border border-field px-2.5 py-0.5 text-xs hover:border-accent hover:text-accent aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-accent">
                      {c.label}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
        <div ref={box} className={wide ? "flex min-h-0 flex-1 items-stretch" : "space-y-4"}>
        <section aria-label={t("src.schema")} className={wide ? "flex min-w-0 shrink-0 flex-col" : undefined} style={wide && sel ? { width: `${split}%` } : wide ? { width: "100%" } : undefined}>
          {wide ? (
            <ProcessCanvas
              processId={`pick:${scope.process.id}`}
              spec={shown ?? spec}
              pools={scope.process.pools}
              issues={[]}
              readOnly
              onChange={() => undefined}
              onOpenStep={setSel}
              onOpenPool={() => undefined}
              onOpenStart={() => setSel(START)}
              pick={{ selectable, current: scope.stepId, selected: sel === START ? null : sel }}
              heightClass="min-h-0 flex-1"
              fitOnResize
            />
          ) : (
            <ul aria-label={t("src.steps")} className="space-y-1">
              <li>
                <button type="button" aria-pressed={sel === START} onClick={() => setSel(START)} className="flex w-full items-center gap-2 rounded-md border border-border px-2 py-2 text-left text-sm aria-pressed:border-accent aria-pressed:bg-accent/10">
                  <Play size={14} aria-hidden className="text-success" />
                  {t("src.start_data")}
                </button>
              </li>
              {list.map((s) => {
                const Icon = KIND_ICONS[s.kind] ?? Flag;
                return (
                  <li key={s.id}>
                    <button type="button" aria-pressed={sel === s.id} onClick={() => setSel(s.id)} className="flex w-full items-center gap-2 rounded-md border border-border px-2 py-2 text-left text-sm aria-pressed:border-accent aria-pressed:bg-accent/10">
                      <Icon size={14} aria-hidden className="text-accent" />
                      <span className="min-w-0 flex-1 truncate">{s.title}</span>
                    </button>
                  </li>
                );
              })}
              {list.length === 0 && <li className="text-xs text-muted">{t("src.no_steps")}</li>}
            </ul>
          )}
        </section>
        {wide && sel && (
          <button
            type="button"
            aria-label={t("src.resize")}
            title={t("src.resize")}
            onPointerDown={startResize}
            onKeyDown={(e) => {
              if (e.key === "ArrowLeft") setSplit((v) => clampSplit(v - 5));
              if (e.key === "ArrowRight") setSplit((v) => clampSplit(v + 5));
            }}
            className="mx-1 w-2 shrink-0 cursor-col-resize touch-none rounded-full bg-border/40 hover:bg-accent/40 focus-visible:bg-accent/40"
          />
        )}
        {sel && (
          <div ref={offer} className={wide ? "min-h-0 min-w-0 flex-1 overflow-y-auto overflow-x-hidden p-1 pl-2" : undefined}>
            {sel === START && (
              <section aria-label={t("src.start_data")}>
                <h3 className="mb-2 text-sm font-semibold">{t("src.start_data")}</h3>
                <StartOffer process={scope.process} value={value} formType={formType} onPick={onPick} />
              </section>
            )}
            {step && (
              <section aria-label={step.title}>
                <h3 className="mb-2 text-sm font-semibold">{step.title}</h3>
                <StepOffer key={step.id} process={scope.process} step={step} value={value} mode={mode} formType={formType} onPick={onPick} />
              </section>
            )}
          </div>
        )}
        </div>
      </div>
    </FullScreenView>
  );
}

/** Przycisk źródła przy polu: czytelny opis wyboru („Weryfikacja klienta > NIP”, „Stała: PL”), klik otwiera wybór. */
export function SourceButton({ label, value, onChange, rows, allowConst = true }: { label: string; value: string; onChange: (v: string) => void; rows?: { key: string; label: string }[]; allowConst?: boolean }) {
  const t = useT();
  const scope = useSourceScope();
  const [open, setOpen] = useState(false);
  const parsed = parseExpr(value);
  const [constMode, setConstMode] = useState(allowConst && !!value && parsed?.kind === "const");
  const text = scope ? describeSource(value, scope.process.spec, t) : value;
  const done = (v: string) => {
    onChange(v);
    setOpen(false);
  };
  const modeBtn = "grid h-9 w-9 shrink-0 place-items-center rounded-md border border-field text-muted hover:border-accent hover:text-accent aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-accent";
  return (
    <div className="flex w-full min-w-0 items-center gap-1.5">
      {constMode ? (
        <input
          className="h-9 min-w-0 flex-1 rounded-md border border-field bg-surface px-2.5 text-sm focus:border-accent focus:outline-none"
          aria-label={`${t("obj.step.src_const_label")}: ${label}`}
          placeholder={t("obj.step.src_const_label")}
          value={parsed?.kind === "const" ? parsed.text : ""}
          onChange={(e) => onChange(e.target.value ? toExpr({ kind: "const", text: e.target.value }) : "")}
        />
      ) : (
        <Button aria-label={`${t("obj.step.pick_source")}: ${label}`} onClick={() => setOpen(true)} className="min-w-0 flex-1 justify-start">
          <span className="min-w-0 truncate">{text}</span>
        </Button>
      )}
      {allowConst && (
        <button
          type="button"
          aria-pressed={constMode}
          aria-label={`${t("src.mode_const")}: ${label}`}
          title={t("src.mode_const")}
          onClick={() => {
            setConstMode(true);
          }}
          className={modeBtn}
        >
          <PenLine size={15} aria-hidden />
        </button>
      )}
      <button
        type="button"
        aria-pressed={!constMode}
        aria-label={`${t("src.mode_process")}: ${label}`}
        title={t("src.mode_process")}
        onClick={() => {
          setConstMode(false);
          setOpen(true);
        }}
        className={modeBtn}
      >
        <Workflow size={15} aria-hidden />
      </button>
      {open && (
        <SourcePicker
          open
          onClose={() => setOpen(false)}
          label={label}
          value={parsed}
          rows={rows}
          onClear={value ? () => done("") : undefined}
          onPick={(p) => done(toExpr(p.kind === "part" ? { kind: "result", step: p.step } : p))}
        />
      )}
    </div>
  );
}

/** Pole formularza jako wybór (do zaznaczenia w drzewie i opisu przycisku). */
export function formPick(f: FormField): PickedSource | null {
  if (f.source === "input") return { kind: "input", path: f.path ?? "" };
  if (f.source !== "step" || !f.step) return null;
  const part = f.part ?? "summary";
  if (part === "field") return { kind: "field", step: f.step, key: f.field ?? "" };
  if (part === "data") return { kind: "data", step: f.step, path: f.path ?? "" };
  if (part === "tool_response") return { kind: "tool", step: f.step, operation: f.operation ?? "", path: f.path ?? "" };
  if (part === "summary" || part === "link" || part === "file" || part === "table") return { kind: "part", step: f.step, part };
  return null;
}

/** Wybór na zmianę pola formularza (`source`, `step`, `part`, `field`, `path`, `operation` jak dotąd). */
export function formPatch(p: PickedSource): Partial<FormField> {
  const clean = { field: "", path: "", operation: "" };
  switch (p.kind) {
    case "input":
      return { source: "input", ...clean, path: p.path };
    case "result":
      return { source: "step", step: p.step, part: "summary", ...clean };
    case "part":
      return { source: "step", step: p.step, part: p.part, ...clean };
    case "field":
      return { source: "step", step: p.step, part: "field", ...clean, field: p.key };
    case "data":
      return { source: "step", step: p.step, part: "data", ...clean, path: p.path };
    case "tool":
      return { source: "step", step: p.step, part: "tool_response", ...clean, operation: p.operation, path: p.path };
    case "const":
      return { source: "const", value: p.text };
    default:
      return {};
  }
}

/** Tabela pokazująca parametr procesu przejmuje jego kolumny (wiersze są kluczowane kolumnami parametru). */
export function inputTableColumns(spec: ProcessSpec, field: FormField, p: PickedSource): Partial<FormField> {
  if (p.kind !== "input" || field.type !== "table") return {};
  const param = allFields(spec.inputs ?? { sections: [] }).find((f) => f.key === p.path);
  return param?.type === "table" && param.columns?.length ? { columns: param.columns.map((c) => ({ ...c })) } : {};
}

/** Opis źródła pola formularza na przycisku. */
export function describeFormSource(f: FormField, scope: SourceScope, t: (k: string, p?: Record<string, string | number>) => string): string {
  const p = formPick(f);
  if (!p) return t("src.none");
  if (p.kind === "part") {
    const title = scope.process.spec.steps.find((s) => s.id === p.step)?.title;
    if (!title) return t("src.custom");
    return p.part === "summary" ? `${title} > ${t("src.whole_result")}` : `${title} > ${t(`form.source.part.${p.part}`)}`;
  }
  return describeSource(toExpr(p), scope.process.spec, t);
}

/** Wybór źródła dla pól formularza kroku (wstrzykiwany do kreatora formularza w module `forms`). */
export function useFormSourcePicker(): { describe: (f: FormField) => string; render: (p: { open: boolean; onClose: () => void; field: FormField; onPick: (patch: Partial<FormField>) => void }) => ReactNode } | undefined {
  const t = useT();
  const scope = useSourceScope();
  return useMemo(
    () =>
      scope
        ? {
            describe: (f: FormField) => describeFormSource(f, scope, t),
            render: ({ open, onClose, field, onPick }) => (
              <SourceScopeProvider value={scope}>
                <SourcePicker open={open} onClose={onClose} label={field.label} value={formPick(field)} mode="form" formType={field.type} onPick={(p) => onPick({ ...formPatch(p), ...inputTableColumns(scope.process.spec, field, p) })} />
              </SourceScopeProvider>
            ),
          }
        : undefined,
    [scope, t],
  );
}
