// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronLeft, ChevronRight, Download, Pencil, Plus, Table2, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, ChoiceField, ConfirmDialog, describeFilter, EmptyState, emptyFilter, FilterBar, FilterBuilder, FormPage, LinkButton, Page, pruneFilter, Segmented, type FilterGroup } from "@/modules/design_system";
import type { Values } from "@/modules/forms";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { FileValue } from "./FileField";
import { useFilterValues } from "./filterValues";
import { lastView, PAGE_SIZES, pageSize, rememberPageSize, rememberView, type ListView } from "./listViews";
import { RecordFields } from "./RecordFields";
import { RecordRuns } from "./RecordRuns";
import { RunForRecord } from "./RunForRecord";
import type { ObjectSection } from "./layout";
import { asFileRef, displayValue, type ObjectField } from "./ObjectsPage";

export { formFor } from "./RecordFields";

/** Komórka rekordu: plik jako miniatura albo nazwa, reszta jako tekst. */
function Cell({ field, value, refs }: { field: ObjectField; value: unknown; refs?: Record<string, string> }) {
  const file = field.type === "file" ? asFileRef(value) : null;
  return file ? <FileValue file={file} /> : <>{displayValue(field, value, refs)}</>;
}

const BASE = "/config/objects";

interface ObjectDetail {
  id: string;
  name: string;
  fields: ObjectField[];
  sections?: ObjectSection[] | null;
}
interface RecordItem {
  id: string;
  data: Record<string, unknown>;
  updated_at: string;
}


function useObject(objectId: string) {
  const [object, setObject] = useState<ObjectDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<ObjectDetail>(`/objects/${objectId}?live=true`).then(setObject, (e: unknown) => setError(humanMessage(e)));
  }, [objectId]);
  return { object, error };
}

/** Wybór widoku listy: kilka widoków obok siebie, więcej w oknie z szukaniem. */
function ViewPicker({ objectId, views, current, onPick }: { objectId: string; views: ListView[]; current: ListView | undefined; onPick: (id: string) => void }) {
  const t = useT();
  const choices = [{ value: "all", label: t("obj.view.all") }, ...views.map((v) => ({ value: v.id, label: v.name }))];
  return (
    <div className="flex flex-wrap items-center gap-2">
      {views.length > 0 &&
        (views.length <= 5 ? (
          <Segmented<string> label={t("obj.view.label")} value={current?.id ?? "all"} onChange={onPick} options={choices} />
        ) : (
          <ChoiceField modal label={t("obj.view.label")} value={current?.id ?? "all"} onChange={onPick} choices={choices} />
        ))}
      {current && (
        <LinkButton to={`${BASE}/${objectId}/views/${current.id}`} variant="ghost" aria-label={`${t("obj.view.edit")}: ${current.name}`} title={`${t("obj.view.edit")}: ${current.name}`}>
          <Pencil size={14} aria-hidden />
        </LinkButton>
      )}
      <LinkButton to={`${BASE}/${objectId}/views/new`} variant="ghost">
        <Plus size={14} aria-hidden />
        {t("obj.view.new")}
      </LinkButton>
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
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<FilterGroup>(emptyFilter);
  const [size, setSize] = useState(() => Number(pageSize()));
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ items?: ListView[] }>(`/objects/${objectId}/views`).then(
      (r) => setViews(r.items ?? []),
      (e: unknown) => {
        setViews([]);
        setError(humanMessage(e));
      },
    );
  }, [objectId]);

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
  const fields = view ? view.columns.map((k) => all.find((f) => f.key === k)).filter((f): f is ObjectField => !!f) : all;
  const runnable = view ? view.run_action : true;
  const linkAt = fields.findIndex((f) => f.type !== "file");
  const filterFields = useMemo(() => all.filter((f) => f.type !== "file").map((f) => ({ key: f.key, label: f.label, type: f.type })), [all]);
  const { renderValue, valueText } = useFilterValues(all);
  const query = useMemo(() => {
    const tree = pruneFilter(filter);
    const searchKey = all[0]?.key ?? "";
    const items = [...(tree.items.length ? [tree] : []), ...(search && searchKey ? [{ field: searchKey, op: "contains", value: search }] : [])];
    const out = new URLSearchParams();
    if (viewId) out.set("view", viewId);
    if (items.length) out.set("filters", JSON.stringify({ op: "and", items }));
    return out.toString();
  }, [filter, search, all, viewId]);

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
  }, [ready, objectId, size, page, query, setPage]);

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const refs = data?.refs ?? {};
  const summary = describeFilter(pruneFilter(filter), (k) => all.find((f) => f.key === k)?.label ?? k, valueText, { and: t("filter.word.and"), or: t("filter.word.or"), contains: t("obj.op.contains"), missing: "" });
  const record = (id: string) => `${BASE}/${objectId}/data/${id}`;
  const name = (r: RecordItem) => (linkAt >= 0 ? displayValue(fields[linkAt], r.data[fields[linkAt]!.key], refs[fields[linkAt]!.key]) : "") || "…";
  return (
    <Page
      title={object?.name ?? t("nav.objects")}
      crumbs={[{ label: t("nav.objects"), to: BASE }, { label: object?.name ?? "…", to: `${BASE}/${objectId}` }]}
      actions={
        <>
          <a href={`/api/objects/${objectId}/records.csv?${query}`} download className="inline-flex items-center justify-center gap-2 rounded-md border border-border bg-raised px-3 py-1.5 text-sm font-medium hover:border-accent/60">
            <Download size={14} aria-hidden />
            {t("obj.export")}
          </a>
          <LinkButton to={`${BASE}/${objectId}/data/new`} variant="primary">
            <Plus size={14} aria-hidden />
            {t("obj.record.new")}
          </LinkButton>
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
        searchLabel={t("obj.record.search")}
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
      {data && total === 0 && <EmptyState icon={Table2} text={t("empty.records")} />}
      {items.length > 0 && (
        <div className="overflow-hidden rounded-lg border border-border">
          <ul className="divide-y divide-border sm:hidden">
            {items.map((r) => (
              <li key={r.id} className="flex items-center gap-2 pr-2">
                <Link to={record(r.id)} className="block min-w-0 flex-1 space-y-0.5 px-3 py-2 text-sm hover:bg-raised">
                  {fields.slice(0, 4).map((f) => (
                    <span key={f.key} className="block truncate">
                      <span className="text-muted">{f.label}: </span>
                      {/* cały wiersz jest odnośnikiem, więc plik tylko z nazwy (bez zagnieżdżonego linku) */}
                      {displayValue(f, r.data[f.key], refs[f.key])}
                    </span>
                  ))}
                </Link>
                {runnable && <RunForRecord compact objectId={objectId} recordId={r.id} name={name(r)} />}
              </li>
            ))}
          </ul>
          <table className="hidden w-full table-fixed text-left text-sm sm:table" aria-label={object?.name}>
            <thead className="bg-raised text-xs text-muted">
              <tr>
                {fields.map((f) => (
                  <th key={f.key} scope="col" className="truncate px-3 py-2 font-medium">
                    {f.label}
                  </th>
                ))}
                {runnable && (
                  <th scope="col" className="w-14 px-3 py-2">
                    <span className="sr-only">{t("record.run")}</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((r) => (
                <tr key={r.id} className="hover:bg-raised">
                  {fields.map((f, i) => (
                    <td key={f.key} className="truncate px-3 py-2">
                      {i === linkAt ? (
                        <Link to={record(r.id)} className="link">
                          {name(r)}
                        </Link>
                      ) : (
                        <Cell field={f} value={r.data[f.key]} refs={refs[f.key]} />
                      )}
                    </td>
                  ))}
                  {runnable && (
                    <td className="px-2 py-1 text-right">
                      <RunForRecord compact objectId={objectId} recordId={r.id} name={name(r)} />
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {total > Number(PAGE_SIZES[0]) && (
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
      )}
    </Page>
  );
}

/** Nowy rekord albo jego zmiana (`/config/objects/:id/data/new|:recordId`). */
export function RecordFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { objectId = "", recordId = "new" } = useParams();
  const editing = recordId !== "new";
  const { object, error: loadError } = useObject(objectId);
  const [values, setValues] = useState<Values>({});
  // pola pokazujemy po wczytaniu rekordu: edytor tekstu wybiera tryb po treści, z którą startuje
  const [loaded, setLoaded] = useState(!editing);
  const [errors, setErrors] = useState<string[]>([]);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  useEffect(() => {
    if (!editing || !object) return;
    api<{ data: Record<string, unknown> }>(`/objects/${objectId}/records/${recordId}`).then(
      (r) => {
        setValues(r.data);
        setLoaded(true);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, object, objectId, recordId]);

  const back = `${BASE}/${objectId}/data`;
  const submit = async () => {
    setBusy(true);
    setFieldErrors({});
    try {
      const data = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== "" && v !== undefined));
      if (editing) await api(`/objects/${objectId}/records/${recordId}`, { method: "PUT", body: { data } });
      else await api(`/objects/${objectId}/records`, { method: "POST", body: { data } });
      navigate(back, { replace: true });
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues : [];
      setFieldErrors(Object.fromEntries(issues.map((i) => [(i.path ?? "").replace(/^(values|data)\./, ""), i.message])));
      setErrors([humanMessage(e)]);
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
    <>
      <FormPage
        title={editing ? t("obj.record.edit") : t("obj.record.new")}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: object?.name ?? "…", to: back }]}
        cancelTo={back}
        onSubmit={submit}
        busy={busy}
        errors={loadError ? [loadError, ...errors] : errors}
        extraActions={
          editing ? (
            <>
              <RunForRecord objectId={objectId} recordId={recordId} />
              <Button variant="ghost" aria-label={t("obj.record.delete")} onClick={() => setDeleting(true)}>
                <Trash2 size={14} aria-hidden />
              </Button>
            </>
          ) : undefined
        }
      >
        {loaded && <RecordFields fields={object?.fields ?? []} sections={object?.sections} values={values} onChange={setValues} errors={fieldErrors} label={object?.name ?? ""} />}
        {editing && <RecordRuns objectId={objectId} recordId={recordId} />}
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.record.delete_title")} message={t("obj.record.delete_confirm")} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
