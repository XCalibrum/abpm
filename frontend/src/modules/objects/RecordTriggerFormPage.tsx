// SPDX-License-Identifier: LicenseRef-ABPM
/** Wyzwalacz rekordu (`/config/objects/:id/record-triggers/new|:triggerId`): zdarzenie, proces z danymi wejściowymi
 *  z rekordu, warunek na polach rekordu, pola zmiany i ostatnie uruchomienia z odnośnikiem do przebiegu. */
import { flagField, textField, useAssistantForm } from "@/shared/assistantForm";
import { Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, emptyFilter, FilterBuilder, FormPage, InputField, PickerChoiceField, pruneFilter, Segmented, Switch, toFilterTree, type FilterGroup } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import { useFilterValues } from "./filterValues";
import type { ObjectField } from "./ObjectsPage";
import { ParamRow } from "./QuickActionFormPage";
import { guess, PROCESS_SOURCE, type ProcessInfo, type QuickParam } from "./quickActions";
import type { RecordTrigger, TriggerEvent, TriggerRun } from "./recordTriggers";

const BASE = "/config/objects";
const PAGE = 20;

function FieldToggles({ fields, value, onChange }: { fields: ObjectField[]; value: string[]; onChange: (v: string[]) => void }) {
  const t = useT();
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">{t("rtrigger.fields")}</span>
      <div role="group" aria-label={t("rtrigger.fields")} className="flex flex-wrap gap-1.5">
        {fields.map((f) => {
          const on = value.includes(f.key);
          return (
            <button
              key={f.key}
              type="button"
              aria-pressed={on}
              onClick={() => onChange(on ? value.filter((k) => k !== f.key) : [...value, f.key])}
              className={cn("rounded-full border px-2.5 py-1 text-xs transition-colors", on ? "border-accent bg-accent/15 text-accent" : "border-border text-muted hover:border-accent hover:text-text")}
            >
              {f.label}
            </button>
          );
        })}
      </div>
      <p className="text-xs text-muted">{t(value.length ? "rtrigger.fields_some" : "rtrigger.fields_any")}</p>
    </div>
  );
}

function RunsCard({ objectId, triggerId }: { objectId: string; triggerId: string }) {
  const t = useT();
  const locale = useLocale();
  const [items, setItems] = useState<TriggerRun[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api<{ items: TriggerRun[]; total: number }>(`/objects/${objectId}/record-triggers/${triggerId}/runs?limit=${PAGE}&offset=${offset}`).then(
      (r) => {
        setItems(r.items);
        setTotal(r.total);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId, triggerId, offset]);
  useEffect(load, [load]);
  const when = (iso: string) => new Date(iso).toLocaleString(locale, { dateStyle: "short", timeStyle: "medium" });
  return (
    <Card
      title={t("rtrigger.runs")}
      collapseKey="object.record_trigger_runs"
      actions={
        <Button variant="ghost" onClick={load}>
          {t("rtrigger.refresh")}
        </Button>
      }
    >
      {error && <Alert>{error}</Alert>}
      {items.length === 0 ? (
        <p className="text-sm text-muted">{t("rtrigger.runs_empty")}</p>
      ) : (
        <ul className="divide-y divide-border text-sm">
          {items.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 py-1.5">
              <span className="text-xs text-muted">{when(r.created_at)}</span>
              <span className={cn("rounded px-1.5 text-xs", r.status === "started" ? "bg-success/15 text-success" : "bg-warning/15 text-warning")}>{t(`rtrigger.status.${r.status}`)}</span>
              <span className="text-xs text-muted">{t(`rtrigger.run_event.${r.event}`)}</span>
              <Link className="link text-xs" to={`${BASE}/${objectId}/data/${r.record_id}`}>
                {t("rtrigger.open_record")}
              </Link>
              {r.run_id && (
                <Link className="link text-xs" to={`/runs/${r.run_id}`}>
                  {t("rtrigger.open_run")}
                </Link>
              )}
              {r.error && <span className="basis-full text-xs text-warning">{r.error}</span>}
            </li>
          ))}
        </ul>
      )}
      {total > PAGE && (
        <div className="flex items-center justify-end gap-2 pt-2 text-xs text-muted">
          <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            {t("rtrigger.prev")}
          </Button>
          <span>{t("rtrigger.page", { from: offset + 1, to: Math.min(offset + PAGE, total), total })}</span>
          <Button variant="ghost" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
            {t("rtrigger.next")}
          </Button>
        </div>
      )}
    </Card>
  );
}

export function RecordTriggerFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { objectId = "", triggerId = "new" } = useParams();
  const editing = triggerId !== "new";
  const [objectName, setObjectName] = useState("…");
  const [fields, setFields] = useState<ObjectField[]>([]);
  const [label, setLabel] = useState("");
  const [description, setDescription] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [event, setEvent] = useState<TriggerEvent>("create");
  const [watched, setWatched] = useState<string[]>([]);
  const [processId, setProcessId] = useState("");
  const [processName, setProcessName] = useState("");
  const [process, setProcess] = useState<ProcessInfo | null>(null);
  const [params, setParams] = useState<QuickParam[]>([]);
  const [condition, setCondition] = useState<FilterGroup>(emptyFilter);
  const [problems, setProblems] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [loadedId, setLoadedId] = useState("");
  const { renderValue, valueText } = useFilterValues(fields);
  const back = `${BASE}/${objectId}`;

  useEffect(() => {
    Promise.all([api<{ name: string; fields: ObjectField[] }>(`/objects/${objectId}?live=true`), editing ? api<{ items: RecordTrigger[] }>(`/objects/${objectId}/record-triggers`) : Promise.resolve(null)]).then(
      ([object, list]) => {
        setObjectName(object.name);
        setFields(object.fields);
        const item = list?.items.find((a) => a.id === triggerId);
        if (!item) return;
        setLabel(item.label);
        setDescription(item.description);
        setEnabled(item.enabled);
        setEvent(item.event);
        setWatched(item.fields);
        setProcessId(item.process_id);
        setProcessName(item.process_name);
        setParams(item.params);
        setCondition(toFilterTree(item.condition));
        setProblems(item.problems);
        setLoadedId(triggerId);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [objectId, triggerId, editing]);

  useEffect(() => {
    if (!processId) return setProcess(null);
    let live = true;
    api<ProcessInfo>(`/objects/${objectId}/quick-actions/process/${processId}`).then(
      (p) => live && setProcess(p),
      (e: unknown) => live && setErrors([humanMessage(e)]),
    );
    return () => {
      live = false;
    };
  }, [objectId, processId]);

  const pickProcess = (id: string) => {
    if (id === processId) return;
    setProcessId(id);
    setParams([]);
    setProblems([]);
    void api<ProcessInfo>(`/objects/${objectId}/quick-actions/process/${id}`).then(
      (p) => setParams(guess(p.inputs, fields, objectId)),
      () => undefined,
    );
  };
  const setParam = (key: string, p: QuickParam | null) => setParams((all) => [...all.filter((x) => x.key !== key), ...(p ? [p] : [])]);
  const takesRecord = !process || process.inputs.some((i) => i.type === "record" && i.object_id === objectId);

  const submit = async () => {
    if (!label.trim() || !processId) {
      setErrors([t(label.trim() ? "quick.no_process" : "rtrigger.no_label")]);
      return false;
    }
    if (process?.id !== processId) return true;
    // niedokończony warunek odpadłby przy zapisie i wyzwalacz działałby bez niego
    if (editing && JSON.stringify(pruneFilter(condition)) !== JSON.stringify(condition) && condition.items.length > 0) {
      setErrors([t("rtrigger.condition_incomplete")]);
      return false;
    }
    setBusy(true);
    setErrors([]);
    try {
      const keys = new Set(process?.inputs.map((i) => i.key));
      const body = { label, description, enabled, event, process_id: processId, params: params.filter((p) => keys.has(p.key)), condition: pruneFilter(condition), fields: event === "create" ? [] : watched };
      await api(`/objects/${objectId}/record-triggers${editing ? `/${triggerId}` : ""}`, { method: editing ? "PUT" : "POST", body });
      if (editing) setProblems([]);
      else navigate(back, { replace: true });
      return true;
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues.map((i) => i.message) : [];
      setErrors(issues.length ? issues : [humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}/record-triggers/${triggerId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  const pickable = fields.filter((f) => f.type !== "file");

  useAssistantForm({ saves: editing, fields: [textField("label", t("rtrigger.label"), label, setLabel, { required: true }), textField("description", t("rtrigger.description"), description, setDescription), flagField("enabled", t("rtrigger.enabled"), enabled, setEnabled)] });
  return (
    <>
      <FormPage
        title={t(editing ? "rtrigger.edit" : "rtrigger.new")}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: objectName, to: back }]}
        cancelTo={back}
        autoSave={editing ? (loadedId === triggerId && process ? [label, description, enabled, event, watched, processId, process.id, params, condition] : null) : undefined}
        submitLabel={editing ? undefined : t("agent.create")}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        extraActions={
          editing ? (
            <Button variant="ghost" aria-label={t("rtrigger.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          ) : undefined
        }
        below={
          <>
            <Card title={t("quick.process")} info={t("rtrigger.process_hint")}>
              <PickerChoiceField label={t("quick.process")} labelHidden source={PROCESS_SOURCE} value={processId || null} currentLabel={process?.name ?? processName} onChange={pickProcess} modalOnly />
              {process && (
                <Link className="link inline-block text-sm" to={`/processes/${process.id}`}>
                  {t("quick.open_process")}
                </Link>
              )}
              {process && !process.published && <p className="text-sm text-warning">{t("quick.not_published")}</p>}
              {process && process.published && !takesRecord && <p className="text-sm text-warning">{t("rtrigger.no_record_param", { name: objectName })}</p>}
            </Card>
            {process && process.inputs.length > 0 && (
              <Card title={t("quick.params")} info={t("quick.params_hint")}>
                <div className="space-y-3">
                  {process.inputs.map((input) => (
                    <ParamRow key={input.key} input={input} objectId={objectId} fields={fields} param={params.find((p) => p.key === input.key)} onChange={(p) => setParam(input.key, p)} />
                  ))}
                </div>
              </Card>
            )}
            <Card title={t("rtrigger.condition")} info={t("rtrigger.condition_hint")}>
              <FilterBuilder label={t("rtrigger.condition_when")} fields={pickable} value={condition} onChange={setCondition} renderValue={renderValue} valueText={valueText} recentKey={objectId} />
            </Card>
            {editing && <RunsCard objectId={objectId} triggerId={triggerId} />}
          </>
        }
      >
        {problems.length > 0 && (
          <Alert>
            <p>{t("rtrigger.problems")}</p>
            <ul className="list-disc pl-5">
              {problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </Alert>
        )}
        <InputField label={t("rtrigger.label")} required maxLength={80} value={label} onChange={setLabel} />
        <InputField label={t("rtrigger.description")} maxLength={500} value={description} onChange={setDescription} />
        <Switch label={t("rtrigger.enabled")} checked={enabled} onChange={setEnabled} />
        <Segmented<TriggerEvent>
          label={t("rtrigger.event")}
          value={event}
          options={(["create", "update", "both"] as const).map((v) => ({ value: v, label: t(`rtrigger.event.${v}`) }))}
          onChange={setEvent}
        />
        {event !== "create" && <FieldToggles fields={pickable} value={watched} onChange={setWatched} />}
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("rtrigger.delete_title")} message={t("rtrigger.delete_confirm", { name: label })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
