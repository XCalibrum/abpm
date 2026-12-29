// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Alert, Button, Card, ConfirmDialog, ImageView, InputField, Page, ProgressIndicator, Segmented } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import { Markdown } from "@/shared/markdown";
import { Chart, makeFormat, type ChartLook, type Point, type Series } from "./charts";
import { Clock } from "./Clock";
import { RecordSections, show, type RecordField, type RecordSection } from "./RecordSections";
import { PageChat } from "./PageChat";
import { PageForm } from "./PageForm";
import { PageButton } from "./PageButton";
import { StyledFrame, usePageCss } from "./PageStyle";
import { Timeline } from "./Timeline";
import { COLUMNS_CLASS, groupsOf } from "./layout";
import { Calendar } from "./Calendar";
import { Gallery } from "./Gallery";
import { Kanban } from "./Kanban";
import { useData } from "./useData";
import { useLocalizedPage } from "./localize";
import { CHART_DEFAULTS, END_PARAM, pagePath, RECORD_PARAM, START_PARAM, type Component, type PageDetail, type PageNav } from "./pagesApi";

type Params = Record<string, string>;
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


/** komponenty bez danych z serwera */
const STATIC = new Set<Component["type"]>(["markdown", "image", "clock", "button"]);
/** komponenty z własnym API (bez ``…/data``) */
const OWN_API = new Set<Component["type"]>(["timeline", "chat", "form", "gallery", "calendar", "kanban"]);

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

function DataTable({ columns, rows, label, open }: { columns: Column[]; rows: Record<string, unknown>[]; label: string; /** adres podstrony otwieranej kliknięciem wiersza */ open?: (id: string) => string }) {
  const t = useT();
  const navigate = useNavigate();
  const to = (r: Record<string, unknown>) => (open && typeof r.id === "string" ? open(r.id) : null);
  const click = (r: Record<string, unknown>) => (e: { target: EventTarget }) => {
    const path = to(r);
    // linki i przyciski w wierszu (także w oknie potwierdzenia) działają po swojemu
    if (path && !(e.target as HTMLElement).closest("a, button, [role=dialog], [data-overlay]")) navigate(path);
  };
  const cell = (r: Record<string, unknown>, c: Column, first: boolean) => {
    const path = first ? to(r) : null;
    return path ? (
      <Link to={path} className="link" aria-label={`${t("pages.open_record")}: ${show(r[c.key]) || t("pages.open_record")}`}>
        {show(r[c.key]) || t("pages.open_record")}
      </Link>
    ) : (
      show(r[c.key])
    );
  };
  if (rows.length === 0) return <p className="text-sm text-muted">{t("pages.no_data")}</p>;
  return (
    <div className="xp-table overflow-hidden rounded-md border border-border">
      <ul className="divide-y divide-border sm:hidden" aria-label={label}>
        {rows.map((r, i) => (
          // klawiatura i czytnik mają link w pierwszym polu, kliknięcie wiersza to tylko skrót dla myszy
          // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions
          <li key={String(r.id ?? i)} onClick={click(r)} className={cn("space-y-0.5 px-3 py-2 text-sm", to(r) && "cursor-pointer hover:bg-raised")}>
            {columns.map((c, n) => (
              <span key={c.key} className="block truncate">
                <span className="text-muted">{c.label}: </span>
                {cell(r, c, n === 0)}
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
            <tr key={String(r.id ?? i)} onClick={click(r)} className={cn(to(r) && "cursor-pointer hover:bg-raised")}>
              {columns.map((c, n) => (
                <td key={c.key} className={cn("truncate px-3 py-2", c.type === "number" && "text-right tabular-nums")}>
                  {cell(r, c, n === 0)}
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

interface BodyProps {
  pageId: string;
  c: Component;
  params: Params;
  setParam: (name: string, value: string) => void;
  /** kilka parametrów naraz (termin wybrany w kalendarzu), pusta wartość usuwa parametr */
  setParams: (values: Params) => void;
  targets: Record<string, string>;
  /** rośnie po każdym zapisie na stronie, żeby inne komponenty odczytały dane od nowa */
  version: number;
  changed: () => void;
}

function Body({ pageId, c, params, setParam, setParams, targets, version, changed }: BodyProps) {
  const t = useT();
  const locale = useLocale();
  const [offset, setOffset] = useState(0);
  const paramsKey = JSON.stringify(params);
  useEffect(() => setOffset(0), [paramsKey]);
  const { data, error } = useData<Record<string, unknown>>(pageId, c.id, params, !STATIC.has(c.type) && !OWN_API.has(c.type), c.type === "table" && c.paginate ? offset : 0, "", version);
  const title = c.title || t(`pages.type.${c.type}`);
  // przejście tylko na stronę, którą oglądający może zobaczyć
  const target = c.open_page_id && c.open_page_id in targets ? c.open_page_id : undefined;
  const openLink = (extra: Params) =>
    target ? (
      <Link to={pagePath(target, { ...params, ...extra })} className="link inline-block text-sm">
        {t("pages.open_page", { name: targets[target] ?? "" })}
      </Link>
    ) : null;
  if (c.type === "button") return <PageButton pageId={pageId} c={c} params={params} targets={targets} />;
  if (c.type === "markdown") return <Markdown text={c.text} />;
  if (c.type === "clock") return <Clock cfg={c} />;
  if (c.type === "timeline") return <Timeline pageId={pageId} c={c} params={params} target={target} />;
  if (c.type === "chat") return <PageChat pageId={pageId} c={c} label={title} />;
  if (c.type === "form")
    return (
      <PageForm
        pageId={pageId}
        c={c}
        params={params}
        label={title}
        onSaved={() => {
          changed();
          // zajęty już termin znika z parametrów, kalendarz pokazuje go jako zajęty
          if (params[START_PARAM] && c.prefill?.some((p) => p.param === START_PARAM || p.param === END_PARAM)) setParams({ [START_PARAM]: "", [END_PARAM]: "" });
        }}
      />
    );
  if (c.type === "gallery") return <Gallery pageId={pageId} c={c} params={params} target={target} version={version} label={title} />;
  if (c.type === "calendar") return <Calendar pageId={pageId} c={c} params={params} target={target} version={version} label={title} onPick={setParams} />;
  if (c.type === "kanban") return <Kanban pageId={pageId} c={c} params={params} target={target} version={version} onChanged={changed} />;
  if (c.type === "image") return <ImageView imageId={c.image_id} crop={c.crop} width={c.width} alt={c.title} />;
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <ProgressIndicator active step={t("pages.loading")} />;
  if (c.type === "kpi") {
    const value = data.value as number | null;
    const text = value === null ? "—" : makeFormat(c, locale)(value);
    return (
      <>
        <p className="xp-kpi-value text-3xl font-semibold tabular-nums" aria-label={`${title}: ${text}`}>{text}</p>
        {openLink({})}
      </>
    );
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
        <DataTable columns={d.columns} rows={d.rows} label={title} open={target ? (id) => pagePath(target, { ...params, [RECORD_PARAM]: id }) : undefined} />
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
  if (data.empty) return <p className="text-sm text-muted">{t(data.missing ? "pages.record_missing" : c.param === RECORD_PARAM ? "pages.record_link_empty" : "pages.record_pick")}</p>;
  const fields = (data.fields as RecordField[]) ?? [];
  const related = (data.related as (TableData & { title: string })[]) ?? [];
  return (
    <div className="space-y-4">
      <RecordSections fields={fields} sections={data.sections as RecordSection[] | undefined} />
      {openLink({ [RECORD_PARAM]: String(data.id) })}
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

/** Parametry strony z adresu (`?params=` jako JSON): filtry strony i rekord z linku. */
function readParams(raw: string | null): Params {
  try {
    const value: unknown = JSON.parse(raw ?? "{}");
    if (!value || typeof value !== "object" || Array.isArray(value)) return {};
    return Object.fromEntries(Object.entries(value).filter((e): e is [string, string] => typeof e[1] === "string" && e[1] !== ""));
  } catch {
    return {};
  }
}

const NO_NAV: PageNav = { crumbs: [], menu: [], targets: {} };

/** Ścieżka powrotu, menu podstron i cele przejść z nazwami w języku użytkownika. */
function useNav(pageId: string): PageNav {
  const [nav, setNav] = useState<{ id: string; nav: PageNav } | null>(null);
  useEffect(() => {
    api<PageNav>(`/pages/${pageId}/nav`).then(
      (n) => setNav({ id: pageId, nav: { ...NO_NAV, ...n } }),
      () => setNav(null),
    );
  }, [pageId]);
  const raw = nav?.id === pageId ? nav.nav : NO_NAV;
  const ids = [...new Set([...raw.crumbs.map((c) => c.id), ...raw.menu.map((c) => c.id), ...Object.keys(raw.targets)])];
  const found = useLocalizedMany(ids.map((id) => `page:${id}:name`));
  const name = (id: string, own: string) => found[`page:${id}:name`] ?? own;
  return {
    crumbs: raw.crumbs.map((c) => ({ ...c, name: name(c.id, c.name) })),
    menu: raw.menu.map((c) => ({ ...c, name: name(c.id, c.name) })),
    targets: Object.fromEntries(Object.entries(raw.targets).map(([id, own]) => [id, name(id, own)])),
  };
}

/** Strona do oglądania (`/pages/:id`): menu podstron, komponenty w dół, filtry strony nad danymi. */
export function PageViewPage() {
  const t = useT();
  const { pageId = "" } = useParams();
  const [rawPage, setPage] = useState<PageDetail | null>(null);
  const page = useLocalizedPage(rawPage?.id === pageId ? rawPage : null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useSearchParams();
  const raw = search.get("params");
  const params = useMemo(() => readParams(raw), [raw]);
  const nav = useNav(pageId);
  const css = usePageCss(pageId);
  useEffect(() => {
    setError(null);
    api<PageDetail>(`/pages/${pageId}`).then(setPage, (e: unknown) => setError(humanMessage(e)));
  }, [pageId]);
  // wybór w filtrze strony zostaje w adresie (bez nowego wpisu w historii), więc „Wstecz” go przywraca
  const setParams = (values: Params) =>
    setSearch(
      (p) => {
        const next: Params = { ...readParams(p.get("params")), ...values };
        const used = Object.fromEntries(Object.entries(next).filter(([, v]) => v));
        if (Object.keys(used).length) p.set("params", JSON.stringify(used));
        else p.delete("params");
        return p;
      },
      { replace: true },
    );
  const setParam = (name: string, value: string) => setParams({ [name]: value });
  const [version, setVersion] = useState(0);
  const changed = useCallback(() => setVersion((v) => v + 1), []);
  const shared = { pageId, params, setParam, setParams, targets: nav.targets, version, changed };
  // element „Style” jest tylko dla edytora
  const groups = useMemo(() => groupsOf((page?.components ?? []).filter((c) => c.type !== "style")), [page]);
  return (
    <Page
      title={page?.name ?? t("nav.pages")}
      crumbs={[{ label: t("nav.pages"), to: "/pages" }, ...nav.crumbs.map((c) => ({ label: c.name, to: `/pages/${c.id}` }))]}
    >
      {error && <Alert>{error}</Alert>}
      {!page && !error && <ProgressIndicator active step={t("pages.loading")} />}
      <StyledFrame scope={pageId} css={css}>
        {nav.menu.length > 0 && (
          <nav aria-label={t("pages.menu")} className="xp-menu">
            <ul className="flex flex-wrap gap-1 border-b border-border pb-2">
              {nav.menu.map((m) => (
                <li key={m.id} className="min-w-0">
                  <Link to={`/pages/${m.id}`} aria-current={m.current ? "page" : undefined} className={cn("xp-menu-link block break-words rounded-md px-3 py-1.5 text-sm", m.current ? "bg-accent/15 font-semibold text-accent" : "text-muted hover:bg-raised hover:text-text")}>
                    {m.name}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        )}
        {page && (
          <div key={page.id} className="space-y-6">
            {groups.map((g) => (
              <section key={g.headerIndex} aria-label={g.header?.title || undefined} className="xp-section space-y-3">
                {g.header && <h2 className="xp-section-title border-b border-border pb-1 text-base font-semibold">{g.header.title}</h2>}
                <div className={cn("grid gap-3", COLUMNS_CLASS[g.cols])}>
                  {g.columns.map((column, k) => (
                    // pusta kolumna zostaje w siatce (np. komponent tylko w prawej), a na telefonie znika
                    <div key={k} className={cn("xp-column min-w-0 space-y-3", column.length === 0 && "hidden md:block")}>
                      {column.map(({ c }) => (
                        <div key={c.id} className="xp-block" data-type={c.type} data-id={c.id}>
                          {c.type === "button" || (STATIC.has(c.type) && !c.title) ? (
                            <Body c={c} {...shared} />
                          ) : (
                            <Card className="xp-card" title={c.title || t(`pages.type.${c.type}`)} collapseKey={`page.view.${page.id}.${c.id}`}>
                              <Body c={c} {...shared} />
                            </Card>
                          )}
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
      </StyledFrame>
    </Page>
  );
}
