// SPDX-License-Identifier: LicenseRef-ABPM
import { useLocalizedObject } from "./localize";
import { ChevronLeft, ChevronRight, Download, Pencil, Plus, Table2, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, ChoiceField, ConfirmDialog, describeFilter, EmptyState, emptyFilter, FilterBar, FilterBuilder, FormPage, HeaderPager, LinkButton, Page, pruneFilter, Segmented, toFilterTree, type FilterGroup, useAutoSave, Editing, ReadOnlyProvider, useReadOnly } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import type { Values } from "@/modules/forms";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { allows, type External } from "./external";
import { ExternalBadge } from "./ExternalBadge";
import { useFilterValues } from "./filterValues";
import { useAssistantView } from "@/modules/view_assistant/screen";
import { markFields } from "@/shared/agentMarks";
import { lastView, PAGE_SIZES, pageSize, rememberPageSize, rememberView, type ListView } from "./listViews";
import { RecordFields } from "./RecordFields";
import { QuickActionsMenu } from "./QuickActionsMenu";
import { RecordRuns } from "./RecordRuns";
import { recordPath, RecordTable, useSelection, type RecordItem } from "./RecordTable";
import { RelatedRecords } from "./RelatedRecords";
import { BulkBar, RunForRecord } from "./RunForRecord";
import { pickLayout, withLayout, type ObjectSection, type RecordLayout } from "./layout";
import { displayValue, type ObjectField } from "./ObjectsPage";
import { useFilterState } from "@/shared/filterState";

export { formFor } from "./RecordFields";

const BASE = "/config/objects";

interface ObjectDetail {
  id: string;
  name: string;
  fields: ObjectField[];
  sections?: ObjectSection[] | null;
  layouts?: RecordLayout[];
  external?: External | null;
}
function useObject(objectId: string) {
  const [rawObject, setObject] = useState<ObjectDetail | null>(null);
  const object = useLocalizedObject(rawObject);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<ObjectDetail>(`/objects/${objectId}?live=true`).then(setObject, (e: unknown) => setError(humanMessage(e)));
  }, [objectId]);
  return { object, raw: rawObject, error };
}

/** Wybór widoku listy: kilka widoków obok siebie, więcej w oknie z szukaniem. */
function ViewPicker({ objectId, views, current, onPick }: { objectId: string; views: ListView[]; current: ListView | undefined; onPick: (id: string) => void }) {
  const t = useT();
  const viewsManage = useCurrentUser().can("object.manage");
  const names = useLocalizedMany(views.map((v) => `objview:${v.id}:name`));
  const shown = (v: ListView) => names[`objview:${v.id}:name`] ?? v.name;
  const choices = [{ value: "all", label: t("obj.view.all") }, ...views.map((v) => ({ value: v.id, label: shown(v) }))];
  return (
    <div className="flex flex-wrap items-center gap-2">
      {views.length > 0 &&
        (views.length <= 5 ? (
          <Segmented<string> label={t("obj.view.label")} value={current?.id ?? "all"} onChange={onPick} options={choices} />
        ) : (
          <ChoiceField modal label={t("obj.view.label")} value={current?.id ?? "all"} onChange={onPick} choices={choices} />
        ))}
      {viewsManage && current && (
        <LinkButton to={`${BASE}/${objectId}/views/${current.id}`} variant="ghost" aria-label={`${t("obj.view.edit")}: ${shown(current)}`} title={`${t("obj.view.edit")}: ${shown(current)}`}>
          <Pencil size={14} aria-hidden />
        </LinkButton>
      )}
      {viewsManage && (
        <LinkButton to={`${BASE}/${objectId}/views/new`} variant="ghost">
          <Plus size={14} aria-hidden />
          {t("obj.view.new")}
        </LinkButton>
      )}
    </div>
  );
}

function Pager({ page, size, total, onPage, onSize }: { page: number; size: number; total: number; onPage: (p: number) => void; onSize: (s: string) => void }) {
  const t = useT();
  return (
    <nav aria-label={t("obj.page.label")} className="flex flex-wrap items-center justify-end gap-2 text-sm">
      <Segmented<string> label={t("obj.page.size")} value={String(size)} onChange={onSize} options={PAGE_SIZES.map((s) => ({ value: s, label: s }))} />
      <span className="text-muted">{t("obj.page.range", { from: (page - 1) * size + 1, to: Math.min(page * size, total), total })}</span>
      <Button aria-label={t("obj.page.prev")} disabled={page <= 1} onClick={() => onPage(page - 1)}>
        <ChevronLeft size={14} aria-hidden />
      </Button>
      <Button aria-label={t("obj.page.next")} disabled={page * size >= total} onClick={() => onPage(page + 1)}>
        <ChevronRight size={14} aria-hidden />
      </Button>
    </nav>
  );
}

/** Dane obiektu (`/config/objects/:id/data`): tabela rekordów w wybranym widoku listy, filtry, strony, eksport CSV. */
export function ObjectDataPage() {
  const t = useT();
  const { objectId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const { object, error: loadError } = useObject(objectId);
  const [views, setViews] = useState<ListView[] | null>(null);
  const [data, setData] = useState<{ items: RecordItem[]; total: number; refs: Record<string, Record<string, string>> } | null>(null);
  const [search, setSearch] = useFilterState("search", "");
  const [filter, setFilter] = useFilterState<FilterGroup>("filter", emptyFilter());
  const [size, setSize] = useState(() => Number(pageSize()));
  const [error, setError] = useState<string | null>(null);
  // sortowanie i kolumny zmienia agent z czatu na ekranie, człowiek przywraca je jednym przyciskiem
  const [sort, setSort] = useState<{ key: string; desc: boolean }>({ key: "", desc: false });
  const [shownColumns, setShownColumns] = useState<string[]>([]);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    api<{ items?: ListView[] }>(`/objects/${objectId}/views`).then(
      (r) => setViews(r.items ?? []),
      (e: unknown) => {
        setViews([]);
        setError(humanMessage(e));
      },
    );
  }, [objectId, reload]);

  // widok z adresu, a po powrocie bez parametru ten wybrany ostatnio
  const wanted = params.get("view") ?? lastView(objectId);
  const view = views?.find((v) => v.id === wanted);
  const viewId = view?.id ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const setPage = useCallback(
    (next: number) =>
      setParams(
        (prev) => {
          const out = new URLSearchParams(prev);
          if (next > 1) out.set("page", String(next));
          else out.delete("page");
          return out;
        },
        { replace: true },
      ),
    [setParams],
  );
  const pickView = (id: string) => {
    const next = id === "all" ? "" : id;
    rememberView(objectId, next);
    setParams(next ? { view: next } : {}, { replace: true });
  };

  const all = useMemo(() => object?.fields ?? [], [object]);
  // kolumny widoku w jego kolejności, usunięte pola odpadają
  const columnKeys = shownColumns.length ? shownColumns : view?.columns;
  const fields = columnKeys ? columnKeys.map((k) => all.find((f) => f.key === k)).filter((f): f is ObjectField => !!f) : all;
  const runnable = view ? view.run_action : true;
  const linkAt = fields.findIndex((f) => f.type !== "file");
  const filterFields = useMemo(() => all.filter((f) => f.type !== "file").map((f) => ({ key: f.key, label: f.label, type: f.type })), [all]);
  const { renderValue, valueText } = useFilterValues(all);
  // źródło zewnętrzne szuka w pierwszym polu tekstowym, bo pierwszą kolumną bywa tam numer
  const searched = (object?.external && all.find((f) => f.type === "text" || f.type === "textarea")) || all[0];
  const query = useMemo(() => {
    const tree = pruneFilter(filter);
    const searchKey = searched?.key ?? "";
    const items = [...(tree.items.length ? [tree] : []), ...(search && searchKey ? [{ field: searchKey, op: "contains", value: search }] : [])];
    const out = new URLSearchParams();
    if (viewId) out.set("view", viewId);
    if (items.length) out.set("filters", JSON.stringify({ op: "and", items }));
    if (sort.key) {
      out.set("sort", sort.key);
      if (sort.desc) out.set("desc", "true");
    }
    return out.toString();
  }, [filter, search, searched, viewId, sort]);

  const ready = !!object && views !== null;
  useEffect(() => {
    if (!ready) return;
    let stop = false;
    api<{ items: RecordItem[]; total: number; refs?: Record<string, Record<string, string>> }>(`/objects/${objectId}/records?limit=${size}&offset=${(page - 1) * size}${query ? `&${query}` : ""}`).then(
      (r) => {
        if (stop) return;
        // strona za końcem (np. po usunięciu rekordów): przejście na ostatnią
        if (!r.items.length && r.total && page > 1) return setPage(Math.ceil(r.total / size));
        setData({ items: r.items, total: r.total, refs: r.refs ?? {} });
        setError(null);
      },
      (e: unknown) => {
        if (stop) return;
        setData(null);
        setError(humanMessage(e));
      },
    );
    return () => void (stop = true);
  }, [ready, objectId, size, page, query, setPage, reload]);

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const refs = data?.refs ?? {};
  const summary = describeFilter(pruneFilter(filter), (k) => all.find((f) => f.key === k)?.label ?? k, valueText, { and: t("filter.word.and"), or: t("filter.word.or"), contains: t("obj.op.contains"), missing: "" });
  const selection = useSelection(`${objectId}?${query}`);
  useAssistantView(
    ready
      ? {
          kind: "object_data",
          objectId,
          title: object.name,
          state: { search, filters: pruneFilter(filter), sort: sort.key, desc: sort.desc, view: viewId, columns: shownColumns, page, page_size: size },
          selected: [...selection.selected.keys()],
          apply: (op, args) => {
            if (op !== "set") return { ok: false };
            if ("search" in args) setSearch(String(args.search));
            if ("filters" in args) setFilter(toFilterTree(args.filters));
            if ("sort" in args) setSort({ key: String(args.sort), desc: !!args.desc });
            if ("columns" in args) setShownColumns(args.columns as string[]);
            if ("page_size" in args) setSize(Number(args.page_size));
            const next = "view" in args ? String(args.view) : null;
            if (next !== null) rememberView(objectId, next);
            const wanted = Number(args.page) || 1;
            setParams(
              (prev) => {
                const out = new URLSearchParams(prev);
                if (next !== null) {
                  if (next) out.set("view", next);
                  else out.delete("view");
                }
                if (wanted > 1) out.set("page", String(wanted));
                else out.delete("page");
                return out;
              },
              { replace: true },
            );
            // widok zapisany przez agenta przed chwilą może jeszcze nie być na liście
            if (next && !views.some((v) => v.id === next)) setReload((n) => n + 1);
            return { ok: true };
          },
          refresh: () => setReload((n) => n + 1),
        }
      : null,
  );
  // pierwsza kolumna otwiera rekord, kolumny „Odwołanie” prowadzą do wskazanego rekordu
  const columns = fields.map((field, i) => {
    if (i === linkAt) return { field, to: (r: RecordItem) => recordPath(objectId, r.id) };
    const target = field.type === "reference" ? field.ref_object : "";
    return target ? { field, to: (r: RecordItem) => (r.data[field.key] ? recordPath(target, String(r.data[field.key])) : null) } : { field };
  });
  const name = (r: RecordItem) => (linkAt >= 0 ? displayValue(fields[linkAt], r.data[fields[linkAt]!.key], refs[fields[linkAt]!.key]) : "") || "…";
  return (
    <Page
      title={object?.name ?? t("nav.objects")}
      crumbs={[{ label: t("nav.objects"), to: BASE }, { label: object?.name ?? "…", to: `${BASE}/${objectId}` }]}
      actions={
        <>
          {object?.external && <ExternalBadge />}
          <a href={`/api/objects/${objectId}/records.csv?${query}`} download className="inline-flex items-center justify-center gap-2 rounded-md border border-border bg-raised px-3 py-1.5 text-sm font-medium hover:border-accent/60">
            <Download size={14} aria-hidden />
            {t("obj.export")}
          </a>
          {object && allows(object, "allow_create") && <Editing><LinkButton to={`${BASE}/${objectId}/data/new`} variant="primary">
            <Plus size={14} aria-hidden />
            {t("obj.record.new")}
          </LinkButton></Editing>}
        </>
      }
    >
      {(loadError || error) && <Alert>{loadError ?? error}</Alert>}
      {ready && <ViewPicker objectId={objectId} views={views} current={view} onPick={pickView} />}
      <FilterBar
        search={search}
        onSearch={(v) => {
          setSearch(v);
          setPage(1);
        }}
        searchLabel={object?.external && searched ? t("obj.ext.search", { name: searched.label }) : t("obj.record.search")}
        label={t("obj.filters")}
        active={summary ? [summary] : []}
      >
        <FilterBuilder
          label={t("obj.filters")}
          fields={filterFields}
          value={filter}
          onChange={(v) => {
            setFilter(v);
            setPage(1);
          }}
          renderValue={renderValue}
          valueText={valueText}
          recentKey={objectId}
        />
      </FilterBar>
      {(sort.key || shownColumns.length > 0) && (
        <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
          {sort.key && <span>{t("view.sorted", { name: `${all.find((f) => f.key === sort.key)?.label ?? sort.key} ${sort.desc ? "↓" : "↑"}` })}</span>}
          {shownColumns.length > 0 && <span>{t("view.columns_changed")}</span>}
          <Button
            variant="ghost"
            onClick={() => {
              setSort({ key: "", desc: false });
              setShownColumns([]);
              setPage(1);
            }}
          >
            {t("view.restore_list")}
          </Button>
        </div>
      )}
      {data && total === 0 && <EmptyState icon={Table2} text={t("empty.records")} />}
      {runnable && <BulkBar objectId={objectId} selected={selection.selected} onClear={selection.clear} />}
      {items.length > 0 && <RecordTable label={object?.name ?? ""} objectId={objectId} columns={columns} items={items} refs={refs} name={name} selection={selection} runnable={runnable} />}
      {total > Number(PAGE_SIZES[0]) && (
        <HeaderPager>
        <Pager
          page={page}
          size={size}
          total={total}
          onPage={setPage}
          onSize={(s) => {
            rememberPageSize(s);
            setSize(Number(s));
            setPage(1);
          }}
        />
        </HeaderPager>
      )}
    </Page>
  );
}

const isTextEntry = (el: EventTarget) => el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && !["checkbox", "radio", "file", "button"].includes(el.type));

/**
 * Pola rekordu w układzie dobranym do wartości. Podczas pisania układ czeka na wyjście z pola, żeby formularz nie
 * przestawiał się po każdym znaku.
 */
function LaidRecordFields({ objectId, object, values, onChange, errors, label, original }: { original: Values; objectId: string; object: ObjectDetail | null; values: Values; onChange: (v: Values) => void; errors: Record<string, string>; label: string }) {
  const typing = useRef(false);
  const [settled, setSettled] = useState(values);
  useEffect(() => {
    if (!typing.current) setSettled(values);
  }, [values]);
  const fields = object?.fields ?? [];
  const layout = pickLayout(object?.layouts, settled, fields);
  const laid = useMemo(() => withLayout(object?.fields ?? [], object?.sections, layout), [object, layout]);
  return (
    <div
      className="space-y-4"
      onFocus={(e) => (typing.current = isTextEntry(e.target))}
      onBlur={(e) => {
        if (!isTextEntry(e.target)) return;
        typing.current = false;
        setSettled(values);
      }}
    >
      <RecordFields objectId={objectId} fields={laid.fields} sections={laid.sections} values={values} onChange={onChange} errors={errors} label={label} collapseScope={`object.${objectId}`} original={original} />
    </div>
  );
}

/** Nowy rekord albo jego zmiana (`/config/objects/:id/data/new|:recordId`). */
export function RecordFormPage() {
  const { objectId = "", recordId = "new" } = useParams();
  return <RecordForm key={`${objectId}/${recordId}`} objectId={objectId} recordId={recordId} />;
}

function RecordForm({ objectId, recordId }: { objectId: string; recordId: string }) {
  const t = useT();
  const navigate = useNavigate();
  const editing = recordId !== "new";
  const { object, raw, error: loadError } = useObject(objectId);
  const [values, setValues] = useState<Values>({});
  /** wartości zapisane na serwerze: od nich zależą dozwolone przejścia */
  const [stored, setStored] = useState<Values>({});
  // pola pokazujemy po wczytaniu rekordu: edytor tekstu wybiera tryb po treści, z którą startuje
  const [loaded, setLoaded] = useState(!editing);
  const [errors, setErrors] = useState<string[]>([]);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  // sam fakt wczytania, nie obiekt: dochodzące tłumaczenia nie mogą pobrać rekordu drugi raz i nadpisać wpisanego tekstu
  const defined = !!object;
  useEffect(() => {
    if (!editing || !defined) return;
    let alive = true;
    api<{ data: Record<string, unknown> }>(`/objects/${objectId}/records/${recordId}`).then(
      (r) => {
        if (!alive) return;
        setValues(r.data);
        setStored(r.data as Values);
        setLoaded(true);
      },
      (e: unknown) => alive && setErrors([humanMessage(e)]),
    );
    return () => void (alive = false);
  }, [editing, defined, objectId, recordId]);

  const back = `${BASE}/${objectId}/data`;
  const secret = useMemo(() => new Set((object?.fields ?? []).filter((f) => f.confidential).map((f) => f.key)), [object]);
  /** każdy zapis rekordu może uruchomić wyzwalacze, więc zmiany z kilku pól idą razem */
  const outer = useReadOnly();
  const locked = editing && !allows(object, "allow_update");
  const auto = useAutoSave(editing && loaded && !locked ? values : null, () => submit(), 4000);
  const marked = useRef<string[]>([]);
  useEffect(() => {
    if (marked.current.length) markFields(marked.current);
  });
  useAssistantView(
    object && loaded && !locked
      ? {
          kind: "record",
          objectId,
          recordId: editing ? recordId : "",
          title: object.name,
          // wartości poufne nie wychodzą poza formularz
          state: { values: Object.fromEntries(Object.entries(values).filter(([k, v]) => !secret.has(k) && v !== "" && v !== undefined)) },
          apply: (op, args) => {
            if (op !== "fill") return { ok: false };
            const wanted = args.values as Values;
            const before = Object.fromEntries(Object.keys(wanted).map((k) => [k, values[k]]));
            setValues((v) => ({ ...v, ...wanted }));
            const labels = Object.keys(wanted).map((k) => object.fields.find((f) => f.key === k)?.label ?? k);
            marked.current = [...new Set([...marked.current, ...labels])];
            markFields(marked.current);
            return {
              ok: true,
              filled: {
                labels,
                saves: editing,
                undo: () => {
                  // czego człowiek od tego czasu nie poprawił sam
                  setValues((now) => ({ ...now, ...Object.fromEntries(Object.keys(wanted).filter((k) => JSON.stringify(now[k]) === JSON.stringify(wanted[k])).map((k) => [k, before[k]])) }));
                  marked.current = marked.current.filter((l) => !labels.includes(l));
                  markFields(marked.current);
                },
              },
            };
          },
          saved: () => (marked.current = []),
          refresh: (ids) => {
            if (!editing || !ids.includes(recordId)) return;
            api<{ data: Record<string, unknown> }>(`/objects/${objectId}/records/${recordId}`).then(
              (r) => {
                auto.accept(r.data);
                setValues(r.data);
                setStored(r.data as Values);
                setErrors([]);
              },
              // usunięty rekord: z powrotem na listę
              () => navigate(back, { replace: true }),
            );
          },
        }
      : null,
  );
  const submit = async () => {
    setBusy(true);
    setFieldErrors({});
    setErrors([]);
    try {
      // puste pole idzie tylko wtedy, gdy czyści zapisaną wartość
      const data = Object.fromEntries(Object.entries(values).filter(([k, v]) => v !== undefined && (v !== "" || (stored[k] ?? "") !== "")));
      if (editing) {
        await api(`/objects/${objectId}/records/${recordId}`, { method: "PUT", body: { data } });
        setStored(values);
      } else {
        await api(`/objects/${objectId}/records`, { method: "POST", body: { data } });
        navigate(back, { replace: true });
      }
      return true;
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues : [];
      setFieldErrors(Object.fromEntries(issues.map((i) => [(i.path ?? "").replace(/^(values|data)\./, ""), i.message])));
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}/records/${recordId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  return (
    <ReadOnlyProvider value={outer || locked}>
      <FormPage
        title={editing ? t("obj.record.edit") : t("obj.record.new")}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: object?.name ?? "…", to: back }]}
        cancelTo={back}
        onSubmit={submit}
        auto={editing ? auto : undefined}
        submitLabel={editing ? undefined : t("agent.create")}
        busy={busy}
        below={editing ? <ReadOnlyProvider value={outer}><RelatedRecords objectId={objectId} recordId={recordId} /></ReadOnlyProvider> : undefined}
        errors={loadError ? [loadError, ...errors] : errors}
        extraActions={
          editing ? (
            <ReadOnlyProvider value={outer}>
              <QuickActionsMenu objectId={objectId} recordId={recordId} />
              <RunForRecord objectId={objectId} recordId={recordId} />
              {allows(object, "allow_delete") && <Editing><Button variant="ghost" aria-label={t("obj.record.delete")} onClick={() => setDeleting(true)}>
                <Trash2 size={14} aria-hidden />
              </Button></Editing>}
            </ReadOnlyProvider>
          ) : undefined
        }
      >
        {loaded && <LaidRecordFields objectId={objectId} object={raw} values={values} onChange={setValues} errors={fieldErrors} label={object?.name ?? ""} original={stored} />}
        {editing && <RecordRuns objectId={objectId} recordId={recordId} />}
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.record.delete_title")} message={t(object?.external ? "obj.ext.record_delete" : "obj.record.delete_confirm")} confirmLabel={t("common.delete")} onConfirm={remove} />
    </ReadOnlyProvider>
  );
}
