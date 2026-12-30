// SPDX-License-Identifier: LicenseRef-ABPM
import { useAssistantList } from "@/shared/assistantList";
import { outline } from "@/shared/outline";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Alert, Button, Card, ChoiceList, ConfirmDialog, ImageView, InputField, Modal, Page, ProgressIndicator, Segmented } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useFilterState } from "@/shared/filterState";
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
import { usePageApi } from "./pageApi";
import { useLocalizedPage } from "./localize";
import { SiteBlock } from "./site";
import { CHART_DEFAULTS, END_PARAM, RECORD_PARAM, START_PARAM, SITE_TYPES, isSite, type Component, type PageDetail, type PageNav } from "./pagesApi";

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
const STATIC = new Set<Component["type"]>(["markdown", "image", "clock", "button", ...SITE_TYPES]);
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

export interface BodyProps {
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

export function Body({ pageId, c, params, setParam, setParams, targets, version, changed }: BodyProps) {
  const t = useT();
  const locale = useLocale();
  const pages = usePageApi();
  const [offset, setOffset] = useState(0);
  const paramsKey = JSON.stringify(params);
  useEffect(() => setOffset(0), [paramsKey]);
  const { data, error } = useData<Record<string, unknown>>(pageId, c.id, params, !STATIC.has(c.type) && !OWN_API.has(c.type), c.type === "table" && c.paginate ? offset : 0, "", version);
  const title = c.title || t(`pages.type.${c.type}`);
  // przejście tylko na stronę, którą oglądający może zobaczyć
  const target = c.open_page_id && c.open_page_id in targets ? c.open_page_id : undefined;
  const openLink = (extra: Params) =>
    target ? (
      <Link to={pages.link(target, { ...params, ...extra })} className="link inline-block text-sm">
        {t("pages.open_page", { name: targets[target] ?? "" })}
      </Link>
    ) : null;
  if (SITE_TYPES.includes(c.type)) return <SiteBlock c={c} pageId={pageId} targets={targets} />;
  if (c.type === "button") return <PageButton pageId={pageId} c={c} params={params} targets={targets} />;
  if (c.type === "markdown") return <Markdown text={c.text} />;
  if (c.type === "clock") return <Clock cfg={c} />;
  if (c.type === "timeline") return <Timeline pageId={pageId} c={c} params={params} target={target} version={version} />;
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
  if (c.type === "image") return <ImageView imageId={c.image_id} crop={c.crop} width={c.width} alt={c.title} src={pages.image(pageId, c.image_id)} />;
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
        <DataTable columns={d.columns} rows={d.rows} label={title} open={target ? (id) => pages.link(target, { ...params, [RECORD_PARAM]: id }) : undefined} />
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
    if (pages.isPublic && options.length > 6) return <OptionPicker label={title} value={value} options={options} labels={labels} onChange={(v) => setParam(c.param, v)} />;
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

type Shared = Omit<BodyProps, "c"> & {
  /** zamiast treści elementu (podgląd w edytorze z przykładowymi danymi) */
  sample?: (c: Component) => ReactNode | undefined;
};

/** Jeden element: na zwykłej stronie aplikacji w zwijanej karcie, na stronie WWW i dla klocków wizytówki bez karty. */
function Block({ c, site, sample, ...shared }: { c: Component; site: boolean } & Shared) {
  const t = useT();
  const body = sample?.(c) ?? <Body c={c} {...shared} />;
  const bare = c.type === "button" || SITE_TYPES.includes(c.type) || (STATIC.has(c.type) && !c.title);
  return (
    <div className="xp-block" data-type={c.type} data-id={c.id}>
      {site && c.type === "button" ? (
        <div className="flex justify-center">{body}</div>
      ) : bare ? (
        body
      ) : site ? (
        // formularz na stronie WWW stoi w ramce, jak na zwykłych stronach
        <div className={cn("space-y-3", c.type === "form" && "rounded-2xl border border-border bg-surface p-4 sm:p-6")}>
          {c.title && <h3 className="text-lg font-bold">{c.title}</h3>}
          {body}
        </div>
      ) : (
        <Card className="xp-card" title={c.title || t(`pages.type.${c.type}`)} collapseKey={`page.view.${shared.pageId}.${c.id}`}>
          {body}
        </Card>
      )}
    </div>
  );
}

const SPACING = { s: "py-4", m: "py-10", l: "py-16 sm:py-24" };
const WIDTH = { normal: "max-w-6xl", narrow: "max-w-3xl", full: "max-w-none" };

function SectionHead({ header, site }: { header: Component; site: boolean }) {
  const centered = header.align === "center";
  const plain = !site && !header.eyebrow && !header.text;
  if (header.hide_title) return null;
  if (plain) return <h2 className={cn("xp-section-title border-b border-border pb-1 text-base font-semibold", centered && "text-center")}>{header.title}</h2>;
  return (
    <div className={cn("flex flex-col gap-3", centered ? "items-center text-center" : "lg:flex-row lg:items-end lg:justify-between lg:gap-10")}>
      <div className="min-w-0 space-y-1">
        {header.eyebrow && <p className="xp-eyebrow text-xs font-bold uppercase tracking-widest text-muted">{header.eyebrow}</p>}
        <h2 className="xp-section-title break-words text-2xl font-bold tracking-tight sm:text-3xl">{header.title}</h2>
      </div>
      {header.text && (
        <div className={cn("min-w-0 max-w-xl text-muted", !centered && "lg:pb-1")}>
          <Markdown text={header.text} />
        </div>
      )}
    </div>
  );
}

/** Układ strony: sekcje, kolumny i komponenty. Element „Style” jest tylko dla edytora. Menu i stopka wizytówki stoją
 *  poza sekcjami, na całą szerokość. */
export function PageBody({ components, site: forced, ...shared }: { components: Component[]; site?: boolean } & Shared) {
  const site = forced ?? isSite(components);
  const pages = usePageApi();
  const parts = useMemo(() => {
    const visible = components.filter((c) => c.type !== "style");
    const out: ({ edge: Component } | { groups: ReturnType<typeof groupsOf> })[] = [];
    let run: Component[] = [];
    const flush = () => {
      if (run.length) out.push({ groups: groupsOf(run) });
      run = [];
    };
    for (const c of visible) {
      if (site && (c.type === "navbar" || c.type === "footer")) {
        flush();
        out.push({ edge: c });
      } else run.push(c);
    }
    flush();
    return out;
  }, [components, site]);
  return (
    <div key={shared.pageId} className={site ? "xp-site" : "space-y-6"}>
      {parts.map((part, n) =>
        "edge" in part ? (
          <div key={part.edge.id} className={cn("px-4 sm:px-6", part.edge.type === "navbar" ? "border-b border-border py-3" : "border-t border-border py-10")}>
            <div className="mx-auto max-w-6xl">
              <Block c={part.edge} site={site} {...shared} />
            </div>
          </div>
        ) : (
          part.groups.map((g) => {
            const h = g.header;
            const background = h?.background ?? "none";
            const inner = (
              <>
                {h && <SectionHead header={h} site={site} />}
                <div className={cn("grid", site ? "gap-6" : "gap-3", COLUMNS_CLASS[g.cols])}>
                  {g.columns.map((column, k) => (
                    // pusta kolumna zostaje w siatce (np. komponent tylko w prawej), a na telefonie znika
                    <div key={k} className={cn("xp-column min-w-0 space-y-3", column.length === 0 && "hidden md:block")}>
                      {column.map(({ c }) => (
                        <Block key={c.id} c={c} site={site} {...shared} />
                      ))}
                    </div>
                  ))}
                </div>
              </>
            );
            return (
              <section
                key={`${n}.${g.headerIndex}`}
                id={h?.anchor ? `xp-${h.anchor}` : undefined}
                aria-label={h?.title || undefined}
                className={cn("xp-section scroll-mt-4", background !== "none" && `xp-bg-${background}`, !site && "space-y-3", !site && background !== "none" && "rounded-xl p-4", site && "px-4 sm:px-6", site && SPACING[h?.spacing ?? "m"], site && h && !h.hide_title && background === "none" && "border-t border-border")}
                style={background === "image" && h?.image_id ? { backgroundImage: `linear-gradient(rgb(13 15 21 / 0.72), rgb(13 15 21 / 0.72)), url("${pages.image(shared.pageId, h.image_id)}")` } : undefined}
              >
                {site ? <div className={cn("mx-auto space-y-8", WIDTH[h?.content_width ?? "normal"])}>{inner}</div> : inner}
              </section>
            );
          })
        ),
      )}
    </div>
  );
}

/** Wybór wartości filtra przez gościa, gdy jest ich więcej niż mieści się w przyciskach: okno z szukaniem i stronami. */
function OptionPicker({ label, value, options, labels, onChange }: { label: string; value: string; options: string[]; labels: Record<string, string>; onChange: (v: string) => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [at, setAt] = useState(0);
  const name = (o: string) => labels[o] ?? o;
  const found = options.filter((o) => name(o).toLocaleLowerCase().includes(q.trim().toLocaleLowerCase()));
  const size = 20;
  const start = Math.min(at, Math.max(0, Math.ceil(found.length / size) - 1)) * size;
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">{label}</span>
      <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full whitespace-normal">
        {value ? name(value) : t("pages.all")}
      </Button>
      {open && (
        <Modal open onOpenChange={setOpen} title={label}>
          <div className="space-y-3">
            <InputField
              label={t("pages.public.search")}
              value={q}
              onChange={(v) => {
                setQ(v);
                setAt(0);
              }}
            />
            <ChoiceList
              label={label}
              value={value}
              choices={[{ value: "", label: t("pages.all") }, ...found.slice(start, start + size).map((o) => ({ value: o, label: name(o) }))]}
              onChange={(v) => {
                onChange(v);
                setOpen(false);
              }}
            />
            {found.length > size && (
              <div className="flex items-center justify-end gap-2 text-xs text-muted">
                <span>{t("picker.range", { from: start + 1, to: Math.min(start + size, found.length), total: found.length })}</span>
                <Button variant="ghost" aria-label={t("pages.page_prev")} disabled={start === 0} onClick={() => setAt(start / size - 1)}>
                  <ChevronLeft size={14} aria-hidden />
                </Button>
                <Button variant="ghost" aria-label={t("pages.page_next")} disabled={start + size >= found.length} onClick={() => setAt(start / size + 1)}>
                  <ChevronRight size={14} aria-hidden />
                </Button>
              </div>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}

/** Parametry strony z adresu (`?params=` jako JSON): filtry strony i rekord z linku. */
export function readParams(raw: string | null): Params {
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

/** Parametry strony z adresu, a po powrocie bez nich te wybrane ostatnio w filtrach (`keep` je zapamiętuje). */
export function usePageParams(pageId: string, raw: string | null): { params: Params; keep: (name: string, value: string) => void } {
  const [kept, setKept] = useFilterState<Params>(`params.${pageId}`, {});
  const params = useMemo(() => ({ ...kept, ...readParams(raw) }), [kept, raw]);
  const keep = useCallback((name: string, value: string) => setKept((prev) => Object.fromEntries(Object.entries({ ...prev, [name]: value }).filter(([, v]) => v))), [setKept]);
  return { params, keep };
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
  const { params, keep } = usePageParams(pageId, raw);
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
  const setParam = (name: string, value: string) => {
    keep(name, value);
    setParams({ [name]: value });
  };
  const [version, setVersion] = useState(0);
  const changed = useCallback(() => setVersion((v) => v + 1), []);
  const shared = { pageId, params, setParam, setParams, targets: nav.targets, version, changed };
  // czat na ekranie: filtry strony i to, co oglądający widzi (w granicach udostępnienia strony)
  const filters = [...new Map((page?.components ?? []).filter((c) => c.type === "filter" && /^[a-zA-Z0-9_]{1,40}$/.test(c.param)).map((c) => [c.param, c])).values()];
  useAssistantList(page ? { params: filters.map((c) => ({ key: c.param, label: c.title || c.param, value: params[c.param] ?? "", set: (v: string) => setParam(c.param, v) })), outline: () => outline() } : null);
  return (
    <Page
      title={page?.name ?? t("nav.pages")}
      crumbs={[{ label: t("nav.pages"), to: "/pages" }, ...nav.crumbs.map((c) => ({ label: c.name, to: `/pages/${c.id}` }))]}
    >
      {error && <Alert>{error}</Alert>}
      {!page && !error && <ProgressIndicator active step={t("pages.loading")} />}
      <StyledFrame scope={pageId} css={css}>
        {nav.menu.length > 0 && !page?.components.some((c) => c.type === "navbar") && (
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
        {page && <PageBody components={page.components} {...shared} />}
      </StyledFrame>
    </Page>
  );
}
