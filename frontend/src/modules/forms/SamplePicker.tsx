// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronRight, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

export interface StepSamples {
  event: unknown;
  data: unknown;
  tools: { operation: string; response: unknown }[];
  from: "run" | "mock";
}

/** Gdzie szukać próbek: proces i krok, którego dane czytają pola (do drzewa pól do kliknięcia). */
export interface SamplesFor {
  processId: string;
}

const MAX_CHILDREN = 40;

/** Próbka danych kroku z ostatniego przebiegu albo z przykładu MOCK jego narzędzi (`null` = nie ma albo się ładuje). */
export function useStepSamples(processId: string | undefined, stepId: string | undefined): StepSamples | null {
  const [samples, setSamples] = useState<StepSamples | null>(null);
  useEffect(() => {
    if (!processId || !stepId) {
      setSamples(null);
      return;
    }
    let live = true;
    api<StepSamples>(`/process-runs/step-samples?process_id=${encodeURIComponent(processId)}&step_id=${encodeURIComponent(stepId)}`).then(
      (r) => live && setSamples(r),
      () => live && setSamples(null),
    );
    return () => {
      live = false;
    };
  }, [processId, stepId]);
  return samples;
}

/** Odnośnik do pliku `{"$file": {name, content_type, size}}`: zmienna plikowa, liść drzewa (nie rozwijamy). */
const fileRef = (v: unknown): { name?: string; content_type?: string } | null => (typeof v === "object" && v !== null && !Array.isArray(v) && "$file" in v && typeof (v as { $file: unknown }).$file === "object" ? ((v as { $file: { name?: string; content_type?: string } }).$file ?? {}) : null);
const isBranch = (v: unknown): v is Record<string, unknown> | unknown[] => typeof v === "object" && v !== null && !fileRef(v);
const entriesOf = (v: unknown): (readonly [string, unknown])[] => (Array.isArray(v) ? v.map((x, i) => [String(i), x] as const) : isBranch(v) ? Object.entries(v) : []);

function preview(v: unknown): string {
  const file = fileRef(v);
  if (file) return `plik: ${file.name ?? ""}${file.content_type ? ` (${file.content_type})` : ""}`;
  if (v === null || v === undefined) return "null";
  if (Array.isArray(v)) return `[${v.length}]`;
  if (typeof v === "object") return "{…}";
  const text = String(v);
  return text.length > 60 ? `${text.slice(0, 59)}…` : text;
}

/** Znacznik typu: kolor i krótki opis (abc, 123, 0/1, liczba elementów, liczba pól). */
function TypeBadge({ value }: { value: unknown }) {
  const t = useT();
  const base = "shrink-0 rounded px-1 font-mono text-[10px] leading-4";
  if (fileRef(value)) return <span className={`${base} bg-warning/15 text-warning`}>file</span>;
  if (Array.isArray(value)) return <span className={`${base} bg-accent/10 text-accent`}>{t("tree.items", { n: value.length })}</span>;
  if (isBranch(value)) return <span className={`${base} bg-raised text-muted`}>{t("tree.fields", { n: Object.keys(value).length })}</span>;
  if (typeof value === "number") return <span className={`${base} bg-sky-500/15 text-sky-600 dark:text-sky-400`}>123</span>;
  if (typeof value === "boolean") return <span className={`${base} bg-violet-500/15 text-violet-600 dark:text-violet-400`}>0/1</span>;
  if (value === null || value === undefined) return <span className={`${base} bg-raised text-muted`}>null</span>;
  return <span className={`${base} bg-success/15 text-success`}>abc</span>;
}

/** Nazwa elementu z jego treści (name, title, id…), żeby „0, 1, 2” w tablicy mówiły, co jest w środku. */
const LABEL_KEYS = ["name", "title", "label", "nazwa", "id", "key", "email", "number"];
function itemLabel(v: unknown): string {
  if (!isBranch(v) || Array.isArray(v)) return "";
  for (const k of LABEL_KEYS) {
    const x = (v as Record<string, unknown>)[k];
    if (typeof x === "string" || typeof x === "number") return String(x);
  }
  return "";
}

function Highlight({ text, query }: { text: string; query: string }) {
  const i = query ? text.toLowerCase().indexOf(query) : -1;
  if (i < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, i)}
      <mark className="rounded-sm bg-warning/30 text-inherit">{text.slice(i, i + query.length)}</mark>
      {text.slice(i + query.length)}
    </>
  );
}

/** Czy węzeł albo coś pod nim pasuje do wyszukiwania (klucz albo wartość). */
function matches(name: string, value: unknown, query: string, depth = 0): boolean {
  if (!query || name.toLowerCase().includes(query)) return true;
  if (!isBranch(value)) return value !== null && value !== undefined && String(value).toLowerCase().includes(query);
  if (depth > 12) return false;
  return entriesOf(value).some(([k, v]) => matches(k, v, query, depth + 1));
}

interface TreeCtx {
  picked: string;
  onPick: (path: string) => void;
  /** które węzły wolno wybrać (reszta tylko do rozwijania) */
  allow?: (value: unknown) => boolean;
  query: string;
  /** numer polecenia „rozwiń/zwiń wszystko” i jego kierunek */
  all: { n: number; open: boolean };
}

function Node({ name, value, path, depth, ctx }: { name: string; value: unknown; path: string; depth: number; ctx: TreeCtx }) {
  const t = useT();
  // gałęzie na drodze do wybranego pola otwarte od razu (edycja istniejącego źródła)
  const [open, setOpen] = useState(depth < 1 || ctx.picked.startsWith(`${path}.`));
  const [limit, setLimit] = useState(MAX_CHILDREN);
  const [seen, setSeen] = useState(ctx.all.n);
  if (seen !== ctx.all.n) {
    setSeen(ctx.all.n);
    setOpen(ctx.all.open);
  }
  const branch = isBranch(value);
  const all = branch ? entriesOf(value) : [];
  const entries = ctx.query ? all.filter(([k, v]) => matches(k, v, ctx.query)) : all;
  const shown = branch && (open || !!ctx.query);
  const isPicked = ctx.picked === path;
  const onPath = !isPicked && ctx.picked.startsWith(`${path}.`);
  const label = itemLabel(value);
  return (
    <li>
      <div className={`flex items-center gap-1 rounded ${isPicked ? "bg-accent/10" : onPath ? "bg-accent/5" : ""}`}>
        {branch ? (
          <button type="button" aria-label={name} aria-expanded={shown} onClick={() => setOpen(!open)} className="grid h-6 w-5 shrink-0 place-items-center text-muted hover:text-text">
            {shown ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
          </button>
        ) : (
          <span className="h-6 w-5 shrink-0" />
        )}
        <button type="button" disabled={ctx.allow ? !ctx.allow(value) : false} onClick={() => ctx.onPick(path)} aria-pressed={isPicked} title={path} className="flex min-w-0 flex-1 items-center gap-2 rounded px-1 py-0.5 text-left text-xs hover:bg-raised disabled:cursor-default disabled:opacity-50 disabled:hover:bg-transparent aria-pressed:text-accent">
          <span className={`shrink-0 font-medium ${/^\d+$/.test(name) ? "font-mono text-muted" : ""}`}>
            <Highlight text={name} query={ctx.query} />
          </span>
          <TypeBadge value={value} />
          {label && <span className="min-w-0 truncate text-muted">{label}</span>}
          {!branch && (
            <span className="min-w-0 truncate text-muted">
              <Highlight text={preview(value)} query={ctx.query} />
            </span>
          )}
        </button>
      </div>
      {shown && (
        <ul className="ml-[0.6rem] border-l border-border pl-1.5">
          {entries.slice(0, limit).map(([k, v]) => (
            <Node key={k} name={k} value={v} path={`${path}.${k}`} depth={depth + 1} ctx={ctx} />
          ))}
          {entries.length > limit && (
            <li>
              <button type="button" onClick={() => setLimit(limit + MAX_CHILDREN)} className="px-6 py-0.5 text-xs link">
                {t("tree.more", { n: entries.length - limit })}
              </button>
            </li>
          )}
        </ul>
      )}
    </li>
  );
}

/** Liczba węzłów do progu (wyszukiwarka tylko przy większych próbkach). */
function countNodes(v: unknown, cap: number): number {
  let n = 0;
  const walk = (x: unknown) => {
    for (const [, c] of entriesOf(x)) {
      if (++n >= cap) return;
      walk(c);
      if (n >= cap) return;
    }
  };
  walk(v);
  return n;
}

/**
 * Drzewo pól próbki: kliknięcie pola wstawia jego ścieżkę (`a.b.0.c`), bez wpisywania. Przy większych próbkach
 * wyszukiwarka (klucze i wartości, z podświetleniem) oraz rozwiń lub zwiń wszystko. Wybrana ścieżka jako okruszki.
 * `fill` zdejmuje limit wysokości (gdy przewija cała kolumna).
 */
export function PathTree({ sample, picked, onPick, label, fill = false, allow }: { sample: unknown; picked: string; onPick: (path: string) => void; label: string; fill?: boolean; allow?: (value: unknown) => boolean }) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [all, setAll] = useState({ n: 0, open: false });
  if (sample === null || sample === undefined) return <p className="text-xs text-muted">{t("form.source.no_sample")}</p>;
  const q = query.trim().toLowerCase();
  const entries = entriesOf(sample).filter(([k, v]) => matches(k, v, q));
  const big = countNodes(sample, 12) >= 12;
  const ctx: TreeCtx = { picked, onPick, allow, query: q, all };
  const tool = "shrink-0 rounded px-1.5 py-0.5 text-[11px] text-muted hover:bg-raised hover:text-text";
  return (
    <div className="overflow-hidden rounded-md border border-border">
      {big && (
        <div className="flex items-center gap-1 border-b border-border bg-raised/40 px-1.5 py-1">
          <Search size={13} aria-hidden className="shrink-0 text-muted" />
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label={`${t("tree.search")}: ${label}`} placeholder={t("tree.search")} className="h-6 min-w-0 flex-1 bg-transparent text-xs focus:outline-none" />
          <button type="button" className={tool} onClick={() => setAll({ n: all.n + 1, open: true })}>
            {t("tree.expand_all")}
          </button>
          <button type="button" className={tool} onClick={() => setAll({ n: all.n + 1, open: false })}>
            {t("tree.collapse_all")}
          </button>
        </div>
      )}
      {picked && (
        <p className="flex flex-wrap items-center gap-0.5 border-b border-border bg-accent/5 px-2 py-1 font-mono text-[11px] text-accent">
          <span className="mr-1 font-sans text-muted">{t("tree.picked")}</span>
          {picked.split(".").map((s, i) => (
            <span key={i} className="flex items-center gap-0.5">
              {i > 0 && <ChevronRight size={11} aria-hidden className="text-muted" />}
              {s}
            </span>
          ))}
        </p>
      )}
      <ul aria-label={label} className={`${fill ? "" : "max-h-64 overflow-y-auto overflow-x-hidden"} overflow-x-hidden p-1`}>
        {entries.slice(0, MAX_CHILDREN).map(([k, v]) => (
          <Node key={k} name={k} value={v} path={k} depth={0} ctx={ctx} />
        ))}
        {entries.length === 0 && <li className="px-2 py-1 text-xs text-muted">{t("tree.no_match")}</li>}
      </ul>
    </div>
  );
}
