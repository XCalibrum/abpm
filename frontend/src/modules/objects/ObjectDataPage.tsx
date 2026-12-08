// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, Plus, Table2, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Button, ConfirmDialog, describeFilter, EmptyState, emptyFilter, FilterBar, FilterBuilder, FormPage, LinkButton, Page, pruneFilter, type FilterGroup } from "@/modules/design_system";
import type { Values } from "@/modules/forms";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { FileValue } from "./FileField";
import { RecordFields } from "./RecordFields";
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
const PAGE = 50;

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

/** Dane obiektu (`/config/objects/:id/data`): tabela rekordów, filtr po filtrowalnych polach, eksport CSV. */
export function ObjectDataPage() {
  const t = useT();
  const { objectId = "" } = useParams();
  const { object, error: loadError } = useObject(objectId);
  const [items, setItems] = useState<RecordItem[]>([]);
  const [refs, setRefs] = useState<Record<string, Record<string, string>>>({});
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<FilterGroup>(emptyFilter);
  const [error, setError] = useState<string | null>(null);
  const filterFields = useMemo(() => (object?.fields ?? []).filter((f) => f.type !== "file").map((f) => ({ key: f.key, label: f.label })), [object]);
  const query = useCallback(() => {
    const tree = pruneFilter(filter);
    const searchKey = object?.fields[0]?.key ?? "";
    const items = [...(tree.items.length ? [tree] : []), ...(search && searchKey ? [{ field: searchKey, op: "contains", value: search }] : [])];
    return items.length ? `&filters=${encodeURIComponent(JSON.stringify({ op: "and", items }))}` : "";
  }, [filter, search, object]);

  const load = useCallback(
    (offset: number) =>
      api<{ items: RecordItem[]; total: number; refs?: Record<string, Record<string, string>> }>(`/objects/${objectId}/records?limit=${PAGE}&offset=${offset}${query()}`).then(
        (r) => {
          setRefs((prev) => (offset ? Object.fromEntries([...new Set([...Object.keys(prev), ...Object.keys(r.refs ?? {})])].map((k) => [k, { ...prev[k], ...r.refs?.[k] }])) : (r.refs ?? {})));
          setItems((prev) => (offset ? [...prev, ...r.items] : r.items));
          setTotal(r.total);
          setError(null);
        },
        (e: unknown) => setError(humanMessage(e)),
      ),
    [objectId, query],
  );
  useEffect(() => {
    if (object) void load(0);
  }, [object, load]);

  const fields = object?.fields ?? [];
  const summary = describeFilter(pruneFilter(filter), (k) => fields.find((f) => f.key === k)?.label ?? k, (v) => String(v ?? ""), { and: t("filter.word.and"), or: t("filter.word.or"), contains: t("obj.op.contains"), missing: "" });
  const active = summary ? [summary] : [];
  return (
    <Page
      title={object?.name ?? t("nav.objects")}
      crumbs={[{ label: t("nav.objects"), to: BASE }, { label: object?.name ?? "…", to: `${BASE}/${objectId}` }]}
      actions={
        <>
          <a href={`/api/objects/${objectId}/records.csv?${query().slice(1)}`} download className="inline-flex items-center justify-center gap-2 rounded-md border border-border bg-raised px-3 py-1.5 text-sm font-medium hover:border-accent/60">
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
      <FilterBar search={search} onSearch={setSearch} searchLabel={t("obj.record.search")} label={t("obj.filters")} active={active}>
        <FilterBuilder label={t("obj.filters")} fields={filterFields} value={filter} onChange={setFilter} recentKey={objectId} />
      </FilterBar>
      {object && items.length === 0 && !error && <EmptyState icon={Table2} text={t("empty.records")} />}
      {items.length > 0 && (
        <div className="overflow-hidden rounded-lg border border-border">
          <ul className="divide-y divide-border sm:hidden">
            {items.map((r) => (
              <li key={r.id}>
                <Link to={`${BASE}/${objectId}/data/${r.id}`} className="block space-y-0.5 px-3 py-2 text-sm hover:bg-raised">
                  {fields.slice(0, 4).map((f) => (
                    <span key={f.key} className="block truncate">
                      <span className="text-muted">{f.label}: </span>
                      {/* cały wiersz jest odnośnikiem, więc plik tylko z nazwy (bez zagnieżdżonego linku) */}
                      {displayValue(f, r.data[f.key], refs[f.key])}
                    </span>
                  ))}
                </Link>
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
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((r) => (
                <tr key={r.id} className="hover:bg-raised">
                  {fields.map((f, i) => (
                    <td key={f.key} className="truncate px-3 py-2">
                      {i === 0 && f.type !== "file" ? (
                        <Link to={`${BASE}/${objectId}/data/${r.id}`} className="link">
                          {displayValue(f, r.data[f.key], refs[f.key]) || "…"}
                        </Link>
                      ) : (
                        <Cell field={f} value={r.data[f.key]} refs={refs[f.key]} />
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items.length < total && (
        <Button onClick={() => void load(items.length)}>{t("obj.record.more", { shown: items.length, total })}</Button>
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
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.record.delete_title")} message={t("obj.record.delete_confirm")} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
