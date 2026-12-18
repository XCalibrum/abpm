// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, Pencil, RefreshCw, Search } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { Modal } from "./Modal";
import { Segmented } from "./Segmented";

/** Kolor TŁA zaznaczenia (domyślnie zielony) — odróżnia model od wykonawcy (niebieski) i wysiłku (bursztyn); etykieta i tekst pozostają neutralne. */
type Tone = "accent" | "success" | "warning";
const TONE_BG: Record<Tone, string> = {
  accent: "bg-accent/20",
  success: "bg-success/20",
  warning: "bg-warning/20",
};

export interface ModelRow {
  id: string;
  label: string;
  detail: string;
  /** powód, dla którego modelu nie da się użyć w agencie (np. brak obsługi narzędzi); wiersz jest wtedy wyszarzony */
  blocked?: string;
}

interface ModelPage {
  items: ModelRow[];
  total: number;
  problem: string | null;
}

const PAGE = 50;
/** do tylu modeli wybór jest w miejscu (przełącznik); więcej — pole z oknem wyboru */
const INLINE_MAX = 4;

function useModels(runtime: string, q: string, limit: number, refresh: number) {
  const [page, setPage] = useState<ModelPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    const params = new URLSearchParams({ runtime, limit: String(limit) });
    if (q) params.set("q", q);
    if (refresh > 0) params.set("refresh", "true");
    api<ModelPage>(`/models?${params}`, { signal: ctrl.signal }).then(setPage, (e: unknown) => {
      if ((e as Error).name !== "AbortError") setError(humanMessage(e));
    });
    return () => ctrl.abort();
  }, [runtime, q, limit, refresh]);
  return { page, error };
}

/** Okno wyboru modelu: szukanie po nazwie, lista stronami, „Domyślny” jako pierwszy wiersz, wpisanie nazwy ręcznie. */
function ModelDialog({ open, onOpenChange, runtime, value, defaultLabel, onPick, title, tone = "success" }: { open: boolean; onOpenChange: (o: boolean) => void; runtime: string; value: string | null; defaultLabel?: string; onPick: (m: string | null) => void; title: string; tone?: Tone }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const h = setTimeout(() => setDebounced(q.trim()), 250);
    return () => clearTimeout(h);
  }, [q]);
  useEffect(() => setLimit(PAGE), [debounced, runtime]);
  const { page, error } = useModels(runtime, debounced, limit, refresh);
  const pick = (m: string | null) => {
    onPick(m);
    onOpenChange(false);
  };
  const typed = q.trim();
  const exact = page?.items.some((m) => m.id === typed) ?? false;
  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      actions={
        <Button variant="ghost" onClick={() => setRefresh((n) => n + 1)} aria-label={t("model.refresh")}>
          <RefreshCw size={14} aria-hidden />
        </Button>
      }
    >
      <div className="space-y-3">
        <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
          <Search size={14} aria-hidden className="text-muted" />
          <input aria-label={t("model.search")} placeholder={t("model.search")} value={q} onChange={(e) => setQ(e.target.value)} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
        </label>
        {(error ?? page?.problem) && <p role="status" className="text-xs text-warning">{error ?? page?.problem}</p>}
        <div role="radiogroup" aria-label={title} className="divide-y divide-border rounded-md border border-border">
          {defaultLabel && !typed && <Row selected={value === null} tone={tone} onClick={() => pick(null)} label={defaultLabel} />}
          {page === null && !error && <p className="px-3 py-2 text-sm text-muted">{t("common.loading")}</p>}
          {page?.items.map((m) => <Row key={m.id} selected={value === m.id} tone={tone} onClick={() => pick(m.id)} label={m.label || m.id} detail={m.detail} disabled={!!m.blocked} />)}
          {page && page.items.length === 0 && !typed && <p className="px-3 py-2 text-sm text-muted">{t("model.empty")}</p>}
          {typed && !exact && <Row selected={false} tone={tone} onClick={() => pick(typed)} label={t("model.use_typed", { name: typed })} />}
        </div>
        {page && page.total > page.items.length && (
          <div className="flex items-center justify-between gap-2 text-xs text-muted">
            <span>{t("model.shown", { shown: page.items.length, total: page.total })}</span>
            <Button variant="ghost" onClick={() => setLimit((n) => n + PAGE)}>{t("model.more")}</Button>
          </div>
        )}
      </div>
    </Modal>
  );
}

function Row({ selected, onClick, label, detail, tone = "success", disabled = false }: { selected: boolean; onClick: () => void; label: string; detail?: string; tone?: Tone; disabled?: boolean }) {
  return (
    <button type="button" role="radio" aria-checked={selected} disabled={disabled} onClick={onClick} className={cn("flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-raised", selected && TONE_BG[tone], disabled && "cursor-not-allowed opacity-50 hover:bg-transparent")}>
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {detail && <span className="truncate text-xs text-muted">{detail}</span>}
      {selected && <Check size={14} aria-hidden className="shrink-0 text-text" />}
    </button>
  );
}

/**
 * Wybór modelu wykonawcy (`GET /models`). `value` = `null` oznacza „domyślny” (gdy podano `defaultLabel`).
 * Krótka lista (Claude) — przełącznik w miejscu; długa (Copilot, API OpenAI) — pole z oknem wyboru
 * (szukanie, strony, nazwa wpisana ręcznie, gdy dostawca nie udostępnia listy).
 */
export function ModelField({ label, runtime, value, onChange, defaultLabel, error, tone = "success" }: { label: string; runtime: string; value: string | null; onChange: (model: string | null) => void; defaultLabel?: string; error?: string | null; tone?: Tone }) {
  const t = useT();
  const id = useId();
  const [open, setOpen] = useState(false);
  const probe = useModels(runtime, "", INLINE_MAX + 1, 0);
  const inline = probe.page !== null && probe.page.total > 0 && probe.page.total <= INLINE_MAX && !probe.page.problem;
  const shown = value ?? defaultLabel ?? t("model.none");
  return (
    <div className="space-y-1">
      <span id={id} className="text-sm text-muted">{label}</span>
      {inline && probe.page ? (
        <div>
          <Segmented<string>
            label={label}
            tone={tone}
            value={value ?? "__default"}
            onChange={(v) => onChange(v === "__default" ? null : v)}
            options={[...(defaultLabel ? [{ value: "__default", label: defaultLabel }] : []), ...probe.page.items.filter((m) => !m.blocked).map((m) => ({ value: m.id, label: m.label || m.id }))]}
          />
        </div>
      ) : (
        <div className="flex items-center gap-2">
          <span aria-labelledby={id} className="min-w-0 flex-1 truncate rounded-md border border-border bg-bg px-3 py-1.5 text-sm" data-testid="model-value">{shown}</span>
          <Button onClick={() => setOpen(true)} aria-label={`${t("model.choose")}: ${label}`}>
            <Pencil size={14} aria-hidden />
            {t("model.choose")}
          </Button>
          <ModelDialog open={open} onOpenChange={setOpen} runtime={runtime} value={value} defaultLabel={defaultLabel} onPick={onChange} title={label} tone={tone} />
        </div>
      )}
      {error && <p className="text-xs text-danger">{error}</p>}
    </div>
  );
}
