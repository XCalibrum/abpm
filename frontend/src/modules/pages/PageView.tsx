// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Alert, Button, Card, ConfirmDialog, ImageView, InputField, Page, Segmented } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { Chart, makeFormat, type ChartLook, type Point, type Series } from "./charts";
import { Clock } from "./Clock";
import { COLUMNS_CLASS, groupsOf } from "./layout";
import { useLocalizedPage } from "./localize";
import { CHART_DEFAULTS, type Component, type PageDetail } from "./pagesApi";

type Params = Record<string, string>;
/** sekcja karty rekordu z API: układ z definicji obiektu */
interface RecordSection {
  title: string;
  columns: number;
  keys: string[];
}
interface Column {
  key: string;
  label: string;
  type: string;
}
interface TableData {
  columns: Column[];
  rows: Record<string, unknown>[];
  total: number;
}

const show = (v: unknown): string => (v === null || v === undefined ? "" : typeof v === "boolean" ? (v ? "tak" : "nie") : Array.isArray(v) ? v.join(", ") : typeof v === "number" ? new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 2 }).format(v) : String(v));

function useData<T>(pageId: string, componentId: string, params: Params, enabled: boolean, offset = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = JSON.stringify(params);
  useEffect(() => {
    if (!enabled) return;
    const ctrl = new AbortController();
    const parts = [key === "{}" ? "" : `params=${encodeURIComponent(key)}`, offset > 0 ? `offset=${offset}` : ""].filter(Boolean);
    const q = parts.length ? `?${parts.join("&")}` : "";
    api<T>(`/pages/${pageId}/components/${componentId}/data${q}`, { signal: ctrl.signal }).then(
      (d) => {
        setData(d);
        setError(null);
      },
      (e: unknown) => {
        if ((e as Error).name !== "AbortError") setError(humanMessage(e));
      },
    );
    return () => ctrl.abort();
  }, [pageId, componentId, key, enabled, offset]);
  return { data, error };
}

/** komponenty bez danych z serwera */
const STATIC = new Set<Component["type"]>(["markdown", "image", "clock"]);

const hasActions = (r: Record<string, unknown>) => typeof r._result === "string" || typeof r._run === "string";

/** Działania wiersza powiązanego rekordu: wyniki zadań, przebieg i „Ponów” (po potwierdzeniu uruchamia proces jeszcze raz). */
function RowActions({ row }: { row: Record<string, unknown> }) {
  const t = useT();
  const navigate = useNavigate();
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const retry = async () => {
    try {
      const run = await api<{ id: string }>(`/process-runs/${String(row._run)}/retry`, { method: "POST" });
      navigate(`/runs/${run.id}`);
    } catch (e) {
      setError(humanMessage(e));
    }
    setConfirm(false);
  };
  return (
    <span className="inline-flex flex-wrap items-center justify-end gap-x-3 gap-y-1">
      {typeof row._result === "string" && (
        <Link to={`/tasks/results?subject=${encodeURIComponent(row._result)}`} className="link">
          {t("pages.results_link")}
        </Link>
      )}
      {typeof row._run === "string" && (
        <Link to={`/runs/${row._run}`} className="link">
          {t("pages.run_link")}
        </Link>
      )}
      {row._retry === true && (
        <button type="button" onClick={() => setConfirm(true)} className="text-warning hover:underline">
          {t("pages.retry")}
        </button>
      )}
      {error && <span role="alert" className="text-xs text-danger">{error}</span>}
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} title={t("pages.retry_title")} message={t("pages.retry_confirm")} confirmLabel={t("pages.retry")} onConfirm={retry} />
    </span>
  );
}

function DataTable({ columns, rows, label }: { columns: Column[]; rows: Record<string, unknown>[]; label: string }) {
  const t = useT();
  if (rows.length === 0) return <p className="text-sm text-muted">{t("pages.no_data")}</p>;
  return (
    <div className="overflow-hidden rounded-md border border-border">
      <ul className="divide-y divide-border sm:hidden" aria-label={label}>
        {rows.map((r, i) => (
          <li key={String(r.id ?? i)} className="space-y-0.5 px-3 py-2 text-sm">
            {columns.map((c) => (
              <span key={c.key} className="block truncate">
                <span className="text-muted">{c.label}: </span>
                {show(r[c.key])}
              </span>
            ))}
            <RowActions row={r} />
          </li>
        ))}
      </ul>
      <table aria-label={label} className="hidden w-full table-fixed text-left text-sm sm:table">
        <thead className="bg-raised text-xs text-muted">
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" className={cn("truncate px-3 py-2 font-medium", c.type === "number" && "text-right")}>
                {c.label}
              </th>
            ))}
            {rows.some(hasActions) && <th scope="col" className="w-48 px-3 py-2" />}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r, i) => (
            <tr key={String(r.id ?? i)}>
              {columns.map((c) => (
                <td key={c.key} className={cn("truncate px-3 py-2", c.type === "number" && "text-right tabular-nums")}>
                  {show(r[c.key])}
                </td>
              ))}
              {rows.some(hasActions) && (
                <td className="px-3 py-2 text-right">
                  <RowActions row={r} />
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Body({ pageId, c, params, setParam }: { pageId: string; c: Component; params: Params; setParam: (name: string, value: string) => void }) {
  const t = useT();
  const locale = useLocale();
  const [offset, setOffset] = useState(0);
  const paramsKey = JSON.stringify(params);
  useEffect(() => setOffset(0), [paramsKey]);
  const { data, error } = useData<Record<string, unknown>>(pageId, c.id, params, !STATIC.has(c.type), c.type === "table" && c.paginate ? offset : 0);
  const title = c.title || t(`pages.type.${c.type}`);
  if (c.type === "markdown") return <Markdown text={c.text} />;
  if (c.type === "clock") return <Clock cfg={c} />;
  if (c.type === "image") return <ImageView imageId={c.image_id} crop={c.crop} width={c.width} alt={c.title} />;
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="text-sm text-muted">{t("pages.loading")}</p>;
  if (c.type === "kpi") {
    const value = data.value as number | null;
    const text = value === null ? "—" : makeFormat(c, locale)(value);
    return <p className="text-3xl font-semibold tabular-nums" aria-label={`${title}: ${text}`}>{text}</p>;
  }
  if (c.type === "chart") {
    const points = (data.points as Point[]) ?? [];
    if (points.length === 0) return <p className="text-sm text-muted">{t("pages.no_data")}</p>;
    const cfg = { ...CHART_DEFAULTS, ...c };
    const look: ChartLook = { kind: cfg.chart, stack: cfg.stack, palette: cfg.palette, legend: cfg.legend, show_values: cfg.show_values, grid: cfg.grid, x_title: cfg.x_title, y_title: cfg.y_title, target: cfg.target ?? null, target_label: cfg.target_label };
    return <Chart points={points} series={(data.series as Series[] | undefined) ?? []} look={look} fmt={makeFormat(cfg, locale)} label={title} />;
  }
  if (c.type === "table") {
    const d = data as unknown as TableData;
    return (
      <>
        <DataTable columns={d.columns} rows={d.rows} label={title} />
        {c.paginate && d.total > c.limit ? (
          <div className="flex items-center justify-end gap-2 text-xs text-muted">
            <span>{t("picker.range", { from: offset + 1, to: offset + d.rows.length, total: d.total })}</span>
            <Button variant="ghost" aria-label={t("pages.page_prev")} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - c.limit))}>
              <ChevronLeft size={14} aria-hidden />
            </Button>
            <Button variant="ghost" aria-label={t("pages.page_next")} disabled={offset + c.limit >= d.total} onClick={() => setOffset(offset + c.limit)}>
              <ChevronRight size={14} aria-hidden />
            </Button>
          </div>
        ) : (
          d.total > d.rows.length && <p className="text-xs text-muted">{t("pages.shown", { shown: d.rows.length, total: d.total })}</p>
        )}
      </>
    );
  }
  if (c.type === "filter") {
    const options = (data.options as string[]) ?? [];
    const labels = (data.labels as Record<string, string> | undefined) ?? {};
    const value = params[c.param] ?? "";
    return options.length <= 6 ? (
      <Segmented<string> label={title} value={value} onChange={(v) => setParam(c.param, v)} options={[{ value: "", label: t("pages.all") }, ...options.map((o) => ({ value: o, label: labels[o] ?? o }))]} />
    ) : (
      <InputField label={title} value={value} onChange={(v) => setParam(c.param, v)} placeholder={t("pages.filter_hint")} />
    );
  }
  // record: jeden rekord w układzie obiektu (sekcje i kolumny z definicji)
  if (data.empty) return <p className="text-sm text-muted">{t(data.missing ? "pages.record_missing" : "pages.record_pick")}</p>;
  const fields = (data.fields as (Column & { value: unknown })[]) ?? [];
  const related = (data.related as (TableData & { title: string })[]) ?? [];
  const byKey = new Map(fields.map((f) => [f.key, f]));
  const sections = (data.sections as RecordSection[] | undefined) ?? [{ title: "", columns: 1, keys: fields.map((f) => f.key) }];
  return (
    <div className="space-y-4">
      {sections.map((sec, k) => (
        <div key={k} className="space-y-2">
          {sec.title && <h3 className="border-b border-border pb-1 text-xs font-semibold uppercase tracking-wide text-muted">{sec.title}</h3>}
          <dl className={cn("grid gap-x-6 gap-y-2", COLUMNS_CLASS[Math.max(1, Math.min(4, sec.columns))])}>
            {sec.keys.flatMap((key) => {
              const f = byKey.get(key);
              return f
                ? [
                    <div key={f.key} className="min-w-0">
                      <dt className="text-xs text-muted">{f.label}</dt>
                      <dd className="truncate text-sm">{show(f.value) || "—"}</dd>
                    </div>,
                  ]
                : [];
            })}
          </dl>
        </div>
      ))}
      {related.map((r) => (
        <div key={r.title} className="space-y-1">
          <h3 className="text-sm font-semibold">
            {r.title} <span className="font-normal text-muted">({r.total})</span>
          </h3>
          <DataTable columns={r.columns} rows={r.rows} label={r.title} />
        </div>
      ))}
    </div>
  );
}

/** Strona do oglądania (`/pages/:id`): komponenty w dół, połowy w parach, filtry strony nad danymi. */
export function PageViewPage() {
  const t = useT();
  const { pageId = "" } = useParams();
  const [rawPage, setPage] = useState<PageDetail | null>(null);
  const page = useLocalizedPage(rawPage);
  const [error, setError] = useState<string | null>(null);
  const [params, setParams] = useState<Params>({});
  useEffect(() => {
    api<PageDetail>(`/pages/${pageId}`).then(setPage, (e: unknown) => setError(humanMessage(e)));
  }, [pageId]);
  const setParam = (name: string, value: string) => setParams((p) => ({ ...p, [name]: value }));
  const groups = useMemo(() => groupsOf(page?.components ?? []), [page]);
  const active = useMemo(() => Object.fromEntries(Object.entries(params).filter(([, v]) => v)), [params]);
  return (
    <Page
      title={page?.name ?? t("nav.pages")}
      crumbs={[{ label: t("nav.pages"), to: "/pages" }]}
    >
      {error && <Alert>{error}</Alert>}
      {page && (
        <div className="space-y-6">
          {groups.map((g) => (
            <section key={g.headerIndex} aria-label={g.header?.title || undefined} className="space-y-3">
              {g.header && <h2 className="border-b border-border pb-1 text-base font-semibold">{g.header.title}</h2>}
              <div className={cn("grid gap-3", COLUMNS_CLASS[g.cols])}>
                {g.columns.map((column, k) => (
                  // pusta kolumna zostaje w siatce (np. komponent tylko w prawej), a na telefonie znika
                  <div key={k} className={cn("min-w-0 space-y-3", column.length === 0 && "hidden md:block")}>
                    {column.map(({ c }) =>
                      STATIC.has(c.type) && !c.title ? (
                        <Body key={c.id} pageId={pageId} c={c} params={active} setParam={setParam} />
                      ) : (
                        <Card key={c.id} title={c.title || t(`pages.type.${c.type}`)}>
                          <Body pageId={pageId} c={c} params={active} setParam={setParam} />
                        </Card>
                      ),
                    )}
                  </div>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </Page>
  );
}
