// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowLeft, ArrowRight, ChevronDown, ChevronRight, FileText, Folder, FolderUp, Pencil, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, EmptyState, FilterBar, folderChain, LinkButton, MultiSegmented, Page, Pagination, PAGE_SIZES, ProgressIndicator, SavedViewsMenu, Segmented, Tabs, TextField, Tile, TileGrid, TileIcon, useSavedViews, usePageSize, useFolders, type DragItem, type FolderItem, type SavedView, FilterRow } from "@/modules/design_system";
import { DRAG_TYPE } from "@/modules/design_system/Tile";
import { FormFill, type Form, type Values } from "@/modules/forms";
import { AdvancedOnly } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { pageParams, savedViewParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { formatTime } from "./RunsPage";
import { DropBar, MoveButton, moveTargets, type MoveTarget, type ProcessFolder } from "./ResultMove";
import type { ResultDetail, ResultItem } from "./runsApi";
import { useFilterState } from "@/shared/filterState";
import { splitValues } from "@/shared/filterValues";

export const RESULTS = "/tasks/results";
interface ResultsState {
  query: string;
  only: "all" | "unread";
  status: string;
}

/** Podmenu ekranu Zadania: do zrobienia i wyniki zadań (zakładki z adresami, więc działa wstecz i odświeżanie). */
export function TasksTabs({ current, unread = 0 }: { current: "open" | "results"; unread?: number }) {
  const t = useT();
  const navigate = useNavigate();
  return (
    <Tabs
      label={t("nav.tasks")}
      value={current}
      onChange={(v) => navigate(v === "open" ? "/tasks" : RESULTS)}
      items={[
        { value: "open", label: t("tasks.tab.open") },
        { value: "results", label: unread > 0 ? t("tasks.tab.results_unread", { count: unread }) : t("tasks.tab.results") },
      ]}
    />
  );
}

/** Wyniki zadań: kafelki z szukaniem i filtrem „nowe”; wynik otwiera się w podwidoku. */
export function ResultsPage() {
  const t = useT();
  const [size, setSize] = usePageSize("rows");
  const saved = useSavedViews<ResultsState>("results");
  const [viewId, setViewId] = useFilterState("view", "");
  /** `place`: skąd są wyniki. W katalogu głównym są wczytane, ale schowane, i nie mogą mignąć po wejściu w folder */
  const [loaded, setItems] = useState<{ place: string; rows: ResultItem[] } | null>(null);
  const [total, setTotal] = useState(0);
  const [unread, setUnread] = useState(0);
  const [query, setQuery] = useFilterState("query", "");
  const [only, setOnly] = useFilterState<"all" | "unread">("only", "all");
  const [status, setStatus] = useFilterState("status", "");
  const [folders, setFolders] = useState<ProcessFolder[]>([]);
  const [folderCounts, setFolderCounts] = useState<Record<string, number>>({});
  const { folders: custom, reload: reloadFolders } = useFolders("results");
  const navigate = useNavigate();
  const [dragged, setDragged] = useState("");
  const [removing, setRemoving] = useState<FolderItem | null>(null);
  const [version, setVersion] = useState(0);
  const [statuses, setStatuses] = useState<string[]>([]);
  const [params] = useSearchParams();
  const subject = params.get("subject") ?? "";
  const process = params.get("process") ?? "";
  const folderId = params.get("folder") ?? "";
  const [offset, setOffset] = useState(0);
  const [prevPlace, setPrevPlace] = useState(`${process}|${folderId}`);
  if (prevPlace !== `${process}|${folderId}`) {
    setPrevPlace(`${process}|${folderId}`);
    setOffset(0);
  }
  const [error, setError] = useState<string | null>(null);
  // bez filtrów w katalogu głównym widać foldery: własne i procesów
  const root = !process && !folderId && !query.trim() && only === "all" && !status && !subject;
  const place = `${process}|${folderId}|${root}`;
  const items = loaded?.place === place ? loaded.rows : null;

  useEffect(() => {
    const ctrl = new AbortController();
    const params = new URLSearchParams({ limit: String(size), offset: String(offset) });
    if (query.trim()) params.set("q", query.trim());
    if (only === "unread") params.set("unread", "true");
    if (process) params.set("process", process);
    if (folderId) params.set("folder", folderId);
    if (status) params.set("status", status);
    if (subject) params.set("subject", subject);
    api<{ items: ResultItem[]; total: number; unread: number; folders?: ProcessFolder[]; folder_counts?: Record<string, number>; statuses?: string[] }>(`/results?${params}`, { signal: ctrl.signal }).then(
      (r) => {
        setItems({ place, rows: r.items });
        setTotal(r.total);
        setUnread(r.unread);
        setFolders(r.folders ?? []);
        setFolderCounts(r.folder_counts ?? {});
        setStatuses(r.statuses ?? []);
      },
      (e: unknown) => (e as Error).name !== "AbortError" && setError(humanMessage(e)),
    );
    return () => ctrl.abort();
  }, [query, only, offset, process, folderId, status, subject, size, version, place]);

  const chain = folderChain(custom, folderId);
  const here = chain.at(-1) ?? null;
  const subfolders = custom.filter((f) => (f.parent_id ?? null) === (folderId || null));
  const showFolders = root && (folders.length > 0 || subfolders.length > 0);
  const current = folders.find((f) => f.name === process);
  const processLabel = current?.label || process;
  const targets = moveTargets(custom, folders, t("results.no_process")).filter((x) => x.key !== (folderId ? `f:${folderId}` : `p:${process}`));
  const state: ResultsState = { query, only, status };
  const active = saved.views.find((v) => v.id === viewId);
  const dirty = active ? JSON.stringify(active.state) !== JSON.stringify(state) : query !== "" || only !== "all" || status !== "";
  const apply = (view: SavedView<ResultsState> | null) => {
    setQuery(view?.state.query ?? "");
    setOnly(view?.state.only ?? "all");
    setStatus(view?.state.status ?? "");
    setViewId(view?.id ?? "");
    setOffset(0);
  };
  const folderUrl = (name: string) => `${RESULTS}?${new URLSearchParams({ process: name })}`;
  const customUrl = (id: string | null) => (id ? `${RESULTS}?${new URLSearchParams({ folder: id })}` : RESULTS);
  useAssistantList({
    params: [
      searchParam(t, query, (v) => (setQuery(v), setOffset(0))),
      statuses.length > 0 && { key: "status", label: t("results.status"), value: status, multi: true, set: (v: string) => (setStatus(v), setOffset(0)), options: [{ value: "", label: t("results.all") }, ...statuses.map((s) => ({ value: s, label: s }))] },
      { key: "only", label: t("results.only"), value: only, set: (v: "all" | "unread") => (setOnly(v), setOffset(0)), options: [{ value: "all", label: t("results.all") }, { value: "unread", label: t("results.unread") }] },
      (custom.length > 0 || folders.length > 0) && {
        key: "folder",
        label: t("view.param.folder"),
        value: folderId ? `f:${folderId}` : process ? `p:${process}` : "",
        set: (v: string) => navigate(v.startsWith("f:") ? customUrl(v.slice(2)) : v ? folderUrl(v.slice(2)) : RESULTS),
        options: [{ value: "", label: t("tasks.tab.results") }, ...custom.map((f) => ({ value: `f:${f.id}`, label: f.name })), ...folders.map((f) => ({ value: `p:${f.name}`, label: f.label || f.name || t("results.no_process") }))],
      },
      ...pageParams(t, Math.floor(offset / size) + 1, (p) => setOffset((p - 1) * size), size, (n) => (setSize(n), setOffset(0)), PAGE_SIZES.rows),
      ...savedViewParams(t, saved.views, viewId, apply, (name, id) => setViewId(saved.save(name, state, id).id)),
    ],
    total,
    // w katalogu głównym widać same foldery, wyniki dopiero po wejściu albo szukaniu
    items: showFolders ? [] : (items ?? []).map((r) => ({ id: r.id, name: r.custom_name || r.headline || r.title })),
    open: `${RESULTS}/{id}`,
    ready: items !== null,
  });

  const run = useCallback(
    async (action: () => Promise<unknown>) => {
      try {
        await action();
        await reloadFolders();
        setVersion((v) => v + 1);
      } catch (e) {
        setError(humanMessage(e));
      }
    },
    [reloadFolders],
  );
  const move = (id: string, target: MoveTarget | null) => {
    setDragged("");
    void run(() => api(`/results/${id}/move`, { method: "POST", body: target?.body ?? {}, note: "save.saved" }));
  };
  const nest = (drag: DragItem, parent: string | null) => {
    if (drag.kind === "folder") void run(() => api(`/folders/${drag.id}`, { method: "PUT", body: parent ? { parent_id: parent } : { to_root: true } }));
  };

  return (
    <Page
      title={here?.name ?? (process ? processLabel : t("nav.tasks"))}
      crumbs={process || here ? [{ label: t("tasks.tab.results"), to: RESULTS }, ...chain.slice(0, -1).map((f) => ({ label: f.name, to: customUrl(f.id) }))] : undefined}
      actions={
        process ? undefined : (
          <>
            {here && (
              <>
                <LinkButton to={`${RESULTS}/folders/${here.id}`} variant="ghost" aria-label={t("folder.edit")}>
                  <Pencil size={14} aria-hidden />
                </LinkButton>
                <Button variant="ghost" aria-label={t("folder.delete")} title={t("folder.delete")} onClick={() => setRemoving(here)}>
                  <Trash2 size={14} aria-hidden />
                </Button>
              </>
            )}
            <LinkButton to={`${RESULTS}/folders/new${here ? `?parent=${here.id}` : ""}`}>
              <Folder size={14} aria-hidden />
              {t("folder.new")}
            </LinkButton>
          </>
        )
      }
    >
      {!process && !here && <TasksTabs current="results" unread={unread} />}
      {error && <Alert>{error}</Alert>}
      {process && current && (
        <TextField label={t("results.folder_name")} value={current.label ?? ""} placeholder={process} onCommit={(label) => void run(() => api("/results/shelves", { method: "PUT", body: { process, label }, note: "save.saved" }))} />
      )}
      <FilterBar viewToggle
        extra={
          <SavedViewsMenu
            views={saved.views}
            activeId={viewId}
            dirty={dirty}
            onApply={apply}
            onSave={(name, id) => setViewId(saved.save(name, state, id).id)}
            onRemove={(id) => {
              saved.remove(id);
              apply(null);
            }}
          />
        }
        search={query}
        onSearch={(v) => {
          setQuery(v);
          setOffset(0);
        }}
        searchLabel={t("results.search")}
        label={t("filters.title")}
        active={[...(only === "unread" ? [t("results.unread")] : []), ...splitValues(status), ...(subject ? [subject] : [])]}
      >
        {statuses.length > 0 && (
          <FilterRow label={t("results.status")}>
            <MultiSegmented
              label={t("results.status")}
              value={status}
              onChange={(v) => {
                setStatus(v);
                setOffset(0);
              }}
              allLabel={t("results.all")}
              options={statuses.map((s) => ({ value: s, label: s }))}
            />
          </FilterRow>
        )}
        <FilterRow label={t("results.only")}>
          <Segmented
            chips
            label={t("results.only")}
            value={only}
            onChange={(v) => {
              setOnly(v);
              setOffset(0);
            }}
            options={[
              { value: "all", label: t("results.all") },
              { value: "unread", label: t("results.unread") },
            ]}
          />
        </FilterRow>
      </FilterBar>
      {(showFolders || here) && (
        <TileGrid label={t("results.folders")}>
          {here && <Tile variant="folder" to={customUrl(here.parent_id)} mark={<TileIcon icon={FolderUp} />} title={t("folder.up")} dnd={{ onDropItem: (d) => (d.kind === "folder" ? nest(d, here.parent_id) : move(d.id, null)) }} />}
          {subfolders.map((f) => (
            <Tile
              key={f.id}
              variant="folder"
              to={customUrl(f.id)}
              mark={<TileIcon icon={Folder} />}
              title={f.name}
              subtitle={t("results.folder_count", { count: folderCounts[f.id] ?? 0 })}
              dnd={{ item: { kind: "folder", id: f.id }, onDropItem: (d) => (d.kind === "folder" ? nest(d, f.id) : move(d.id, { key: `f:${f.id}`, label: f.name, body: { folder_id: f.id } })) }}
            />
          ))}
          {showFolders &&
            !here &&
            folders.map((f) => (
              <Tile
                key={`p:${f.name}`}
                to={folderUrl(f.name)}
                mark={<TileIcon icon={Folder} />}
                title={f.label || f.name || t("results.no_process")}
                subtitle={t("results.folder_count", { count: f.count })}
                meta={[f.label ? f.name : null, f.last ? formatTime(f.last) : null, f.unread > 0 ? <strong key="new" className="text-accent">{t("results.folder_new", { count: f.unread })}</strong> : null].filter(Boolean)}
              />
            ))}
        </TileGrid>
      )}
      <ProgressIndicator active={!error && items === null} />
      {!showFolders && items && items.length === 0 && subfolders.length === 0 && <EmptyState icon={FileText} text={t("results.empty")} />}
      {!showFolders && items && items.length > 0 && (
        <div
          onDragStart={(e) => {
            const raw = e.dataTransfer.getData(DRAG_TYPE);
            if (!raw) return;
            const { id } = JSON.parse(raw) as DragItem;
            // pas pojawia się po starcie przeciągania, inaczej przeglądarka potrafi je przerwać
            setTimeout(() => setDragged(id), 0);
          }}
          onDragEnd={() => setDragged("")}
        >
          <TileGrid label={t("tasks.tab.results")}>
            {items.map((r) => {
              const title = r.custom_name || r.headline || r.title;
              const moved = Boolean(r.folder_id || r.shelf);
              return (
                <Tile
                    key={r.id}
                    to={`${RESULTS}/${r.id}`}
                    mark={<TileIcon icon={FileText} />}
                    title={title}
                    subtitle={r.custom_note || r.summary || [process && !moved ? "" : r.process_name, r.subject ? `${r.subject.object} ${r.subject.value}` : ""].filter(Boolean).join(" · ")}
                    meta={[
                      moved ? t("results.origin", { process: r.process_name }) : null,
                      r.status || null,
                      ...(r.highlights ?? []).slice(0, 3).map((h) => `${h.label}: ${h.value}`),
                      formatTime(r.created_at),
                      r.read ? null : <strong key="new" className="text-accent">{t("results.new")}</strong>,
                    ].filter(Boolean)}
                    dnd={{ item: { kind: "item", id: r.id } }}
                    action={<MoveButton name={title} targets={targets} onMove={(x) => move(r.id, x)} onBack={moved ? () => move(r.id, null) : undefined} />}
                />
              );
            })}
          </TileGrid>
        </div>
      )}
      {dragged && targets.length > 0 && <DropBar targets={targets} onDrop={(x) => move(dragged, x)} />}
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(o) => !o && setRemoving(null)}
        title={t("folder.delete_title")}
        message={removing ? t("folder.delete_confirm_moves", { name: removing.name, count: folderCounts[removing.id] ?? 0 }) : ""}
        confirmLabel={t("common.delete")}
        onConfirm={async () => {
          const target = removing;
          if (!target) return;
          setRemoving(null);
          await run(() => api(`/folders/${target.id}`, { method: "DELETE" }));
          navigate(customUrl(target.parent_id), { replace: true });
        }}
      />
      {!showFolders && items && <Pagination top kind="rows" page={Math.floor(offset / size) + 1} size={size} total={total} onPage={(p) => setOffset((p - 1) * size)} onSize={(n) => (setSize(n), setOffset(0))} />}
    </Page>
  );
}

/** Opis pochodzenia pola: z którego kroku, co wpisał człowiek, stała albo dane systemowe. */
function origin(t: ReturnType<typeof useT>, s: ResultDetail["sources"][number]): string {
  if (s.source === "step") return t("results.from_step", { step: s.step_title || s.step_id, part: t(`results.part.${s.part}`) });
  if (s.source === "system") return t("results.from_system");
  if (s.source === "const") return t("results.from_const");
  if (s.source === "input") return t("results.from_input");
  return t("results.from_human");
}

/** Panel „Skąd te dane”: oś kroków (chipy ze strzałkami) i lista pól z ich źródłem. */
function Provenance({ result }: { result: ResultDetail }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const steps = [...new Set(result.sources.filter((s) => s.source === "step" && (s.step_title || s.step_id)).map((s) => s.step_title || s.step_id))];
  return (
    <Card title={t("results.provenance")}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex items-center gap-1.5 text-sm link">
        {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
        {open ? t("results.provenance_hide") : t("results.provenance_show")}
      </button>
      {open && (
        <div className="space-y-3">
          <ol aria-label={t("results.flow")} className="flex flex-wrap items-center gap-2 text-xs">
            {[...steps, result.title].map((name, i, all) => (
              <li key={`${name}-${i}`} className="flex items-center gap-2">
                <span className={i === all.length - 1 ? "rounded-md bg-accent/15 px-2 py-1 font-medium text-accent" : "rounded-md border border-border px-2 py-1"}>{name}</span>
                {i < all.length - 1 && <ArrowRight size={12} aria-hidden className="text-muted" />}
              </li>
            ))}
          </ol>
          <ul className="divide-y divide-border text-sm">
            {result.sources.map((s) => (
              <li key={s.key} className="flex flex-wrap items-baseline justify-between gap-2 py-1.5">
                <span className="font-medium">{s.label}</span>
                <span className="text-xs text-muted">{origin(t, s)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

/** Nagłówek raportu końcowego agenta na początku linii: „Podsumowanie:” (także jako **pogrubienie** albo nagłówek Markdown). */
const REPORT_HEAD = /^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?Podsumowanie:?(?:\*\*)?:?[ \t]*$/gim;

/** Odcina od tekstu końcowy raport agenta. Bez treści przed nagłówkiem nic nie odcina. */
export function splitReport(text: string): { body: string; report: string } {
  let at = -1;
  for (const m of text.matchAll(REPORT_HEAD)) at = m.index;
  if (at <= 0 || !text.slice(0, at).trim()) return { body: text, report: "" };
  return { body: text.slice(0, at).trimEnd(), report: text.slice(at).trim() };
}

/** Wartości formularza bez raportów agenta (z pól tekstowych z kroku) oraz same raporty z etykietami pól. */
function splitReports(form: Form, values: Values): { values: Values; reports: { key: string; label: string; text: string }[] } {
  const out: Values = { ...values };
  const reports: { key: string; label: string; text: string }[] = [];
  for (const f of form.sections.flatMap((s) => s.fields)) {
    const v = values[f.key];
    if (f.source !== "step" || f.part !== "summary" || typeof v !== "string") continue;
    const { body, report } = splitReport(v);
    if (!report) continue;
    out[f.key] = body;
    reports.push({ key: f.key, label: f.label, text: report });
  }
  return { values: out, reports };
}

/** Domyślnie zwinięta sekcja z raportami końcowymi agentów. */
function Reports({ reports }: { reports: { key: string; label: string; text: string }[] }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <Card title={t("results.reports")}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex items-center gap-1.5 text-sm link">
        {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
        {open ? t("results.provenance_hide") : t("results.reports_show")}
      </button>
      {open && (
        <ul className="divide-y divide-border text-sm">
          {reports.map((r) => (
            <li key={r.key} className="space-y-1 py-2">
              {reports.length > 1 && <p className="text-xs text-muted">{r.label}</p>}
              <Markdown text={r.text} />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** Szczegóły wyniku: formularz tylko do odczytu (z prawdziwą tabelą). Raport agenta i pochodzenie danych tylko w widoku zaawansowanym. */
export function ResultPage() {
  const t = useT();
  const { resultId = "" } = useParams();
  const [result, setResult] = useState<ResultDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  // zawsze do folderu, w którym wynik leży (bez zgadywania z historii)
  const home: Record<string, string> = result?.folder_id ? { folder: result.folder_id } : { process: result?.shelf || result?.process_name || "" };
  const back = () => navigate(Object.values(home)[0] ? `${RESULTS}?${new URLSearchParams(home)}` : RESULTS);

  useEffect(() => {
    api<ResultDetail>(`/results/${resultId}`).then(
      (r) => {
        setResult(r);
        if (!r.read) void api(`/results/${resultId}/read`, { method: "POST", note: "save.read" }).catch(() => undefined);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [resultId]);

  const rename = async (change: { name?: string; note?: string }) => {
    if (!result) return;
    try {
      const saved = await api<ResultDetail>(`/results/${resultId}`, {
        method: "PUT",
        body: { name: result.custom_name ?? "", note: result.custom_note ?? "", ...change },
        note: "save.saved",
      });
      setResult(saved);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  return (
    <Page
      title={result?.custom_name || result?.headline || result?.title || ""}
      comments={resultId ? { kind: "result", id: resultId } : undefined}
      crumbs={[
        { label: t("tasks.tab.results"), to: RESULTS },
        ...(result?.process_name ? [{ label: result.process_name, to: `${RESULTS}?${new URLSearchParams({ process: result.process_name })}` }] : []),
      ]}
      actions={
        <Button onClick={back}>
          <ArrowLeft size={14} aria-hidden />
          {result?.process_name ? t("results.all_of_process") : t("common.back")}
        </Button>
      }
    >
      {error && <Alert>{error}</Alert>}
      {result && (() => {
        const { values, reports } = splitReports(result.form as Form, result.values as Values);
        return (
          <>
            <Card title={t("tasks.tab.results")}>
            <p className="text-xs text-muted">
              {result.process_name} · {formatTime(result.created_at)}
            </p>
            <TextField label={t("results.name")} value={result.custom_name ?? ""} placeholder={result.headline || result.title} onCommit={(v) => void rename({ name: v })} />
            <TextField label={t("results.note")} value={result.custom_note ?? ""} rows={3} placeholder={result.summary} onCommit={(v) => void rename({ note: v })} />
            {result.summary && !result.custom_note && <p className="text-sm">{result.summary}</p>}
            {result.highlights && result.highlights.length > 0 && (
              <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
                {result.highlights.map((h) => (
                  <div key={h.label} className="flex gap-1.5">
                    <dt className="text-muted">{h.label}</dt>
                    <dd className="font-medium">{h.value}</dd>
                  </div>
                ))}
              </dl>
            )}
            <FormFill form={result.form as Form} values={values} onChange={() => undefined} label={result.title} readOnly />
            </Card>
            <AdvancedOnly>
              {reports.length > 0 && <Reports reports={reports} />}
              <Provenance result={result} />
            </AdvancedOnly>
          </>
        );
      })()}
    </Page>
  );
}
