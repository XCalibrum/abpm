// SPDX-License-Identifier: LicenseRef-ABPM
/** Szybka akcja obiektu (`/config/objects/:id/quick-actions/new|:actionId`): etykieta, opis, ikona, proces z danymi
 *  wejściowymi z pól rekordu albo stałymi i reguła widoczności. */
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Alert,
  Button,
  Card,
  ChoiceField,
  ConfirmDialog,
  emptyFilter,
  FilterBuilder,
  FormPage,
  InputField,
  PickerChoiceField,
  pruneFilter,
  Segmented,
  Switch,
  toFilterTree,
  type FilterGroup,
  type PickerSource,
} from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { cn } from "@/shared/cn";
import { useFilterValues } from "./filterValues";
import type { ObjectField } from "./ObjectsPage";
import { QUICK_ICONS, type ParamSource, type ProcessInfo, type ProcessInput, type QuickAction, type QuickParam } from "./quickActions";

const BASE = "/config/objects";

interface ProcessItem {
  id: string;
  name: string;
  folder_id?: string | null;
}
const PROCESS_SOURCE: PickerSource<ProcessItem> = { path: "/processes", folderScope: "processes", toItem: (p) => ({ id: p.id, label: p.name, folder_id: p.folder_id }) };

type Source = ParamSource | "none";

/** Pola rekordu, które pasują do parametru: dla parametru „Rekord” tylko „Odwołanie” do jego obiektu. */
const fieldsFor = (input: ProcessInput, fields: ObjectField[]) => (input.type === "record" ? fields.filter((f) => f.type === "reference" && f.ref_object === input.object_id) : fields.filter((f) => f.type !== "file"));

/** Podpowiedź po wyborze procesu: rekord tego obiektu jako „Ten rekord”, pole o tym samym kluczu albo etykiecie jako pole rekordu. */
function guess(inputs: ProcessInput[], fields: ObjectField[], objectId: string): QuickParam[] {
  const out: QuickParam[] = [];
  for (const input of inputs) {
    if (input.type === "record" && input.object_id === objectId) {
      out.push({ key: input.key, source: "record" });
      continue;
    }
    const label = input.label.trim().toLowerCase();
    const same = fieldsFor(input, fields).find((f) => f.key === input.key || f.label.trim().toLowerCase() === label);
    if (same) out.push({ key: input.key, source: "field", field: same.key });
  }
  return out;
}

function ConstantValue({ input, value, onChange }: { input: ProcessInput; value: unknown; onChange: (v: unknown) => void }) {
  const t = useT();
  const label = t("quick.param.value");
  if (input.type === "boolean") return <Switch label={label} checked={value === true} onChange={onChange} />;
  if (input.type === "choice" && input.options.length)
    return <ChoiceField label={label} choices={input.options.map((o) => ({ value: o.key, label: o.label }))} value={typeof value === "string" ? value : null} onChange={onChange} />;
  const type = input.type === "number" ? "number" : input.type === "date" ? "date" : "text";
  return <InputField label={label} type={type} value={value === undefined || value === null ? "" : String(value)} onChange={(v) => onChange(type === "number" && v !== "" ? Number(v) : v)} />;
}

function ParamRow({ input, objectId, fields, param, onChange }: { input: ProcessInput; objectId: string; fields: ObjectField[]; param: QuickParam | undefined; onChange: (p: QuickParam | null) => void }) {
  const t = useT();
  const source: Source = param?.source ?? "none";
  const options: { value: Source; label: string }[] = [{ value: "none", label: t(input.required ? "quick.param.none_required" : "quick.param.none") }];
  if (input.type === "record" && input.object_id === objectId) options.push({ value: "record", label: t("quick.param.record") });
  if (input.type !== "table") options.push({ value: "field", label: t("quick.param.field") });
  if (input.type !== "record" && input.type !== "table") options.push({ value: "value", label: t("quick.param.const") });
  const matching = fieldsFor(input, fields);
  return (
    <fieldset className="space-y-2 rounded-lg border border-border p-3">
      <legend className="px-1 text-sm font-medium">
        {input.label || input.key}
        {input.required && <span className="text-danger"> *</span>}
      </legend>
      <Segmented<Source>
        label={t("quick.param.source", { name: input.label || input.key })}
        value={source}
        options={options}
        onChange={(next) => onChange(next === "none" ? null : { key: input.key, source: next, ...(next === "field" ? { field: matching[0]?.key ?? "" } : {}), ...(next === "value" ? { value: input.type === "boolean" ? false : "" } : {}) })}
      />
      {source === "field" &&
        (matching.length ? (
          <ChoiceField label={t("quick.param.field_pick")} choices={matching.map((f) => ({ value: f.key, label: f.label }))} value={param?.field || null} onChange={(field) => onChange({ key: input.key, source: "field", field })} />
        ) : (
          <p className="text-sm text-warning">{t(input.type === "record" ? "quick.param.no_reference" : "quick.param.no_fields")}</p>
        ))}
      {source === "value" && <ConstantValue input={input} value={param?.value} onChange={(value) => onChange({ key: input.key, source: "value", value })} />}
      {source === "none" && input.required && <p className="text-xs text-danger">{t("quick.param.required")}</p>}
    </fieldset>
  );
}

function IconPicker({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useT();
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">{t("quick.icon")}</span>
      <div role="radiogroup" aria-label={t("quick.icon")} className="flex flex-wrap gap-1.5">
        {Object.entries(QUICK_ICONS).map(([name, Icon]) => (
          <button
            key={name}
            type="button"
            role="radio"
            aria-checked={value === name}
            aria-label={name}
            title={name}
            onClick={() => onChange(name)}
            className={cn("grid h-9 w-9 place-items-center rounded-lg border transition-colors", value === name ? "border-accent bg-accent/15 text-accent" : "border-border text-muted hover:border-accent hover:text-text")}
          >
            <Icon size={17} aria-hidden />
          </button>
        ))}
      </div>
    </div>
  );
}

export function QuickActionFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { objectId = "", actionId = "new" } = useParams();
  const editing = actionId !== "new";
  const [objectName, setObjectName] = useState("…");
  const [fields, setFields] = useState<ObjectField[]>([]);
  const [label, setLabel] = useState("");
  const [description, setDescription] = useState("");
  const [icon, setIcon] = useState("zap");
  const [processId, setProcessId] = useState("");
  const [processName, setProcessName] = useState("");
  const [process, setProcess] = useState<ProcessInfo | null>(null);
  const [params, setParams] = useState<QuickParam[]>([]);
  const [visibility, setVisibility] = useState<FilterGroup>(emptyFilter);
  const [problems, setProblems] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const { renderValue, valueText } = useFilterValues(fields);
  const back = `${BASE}/${objectId}`;

  useEffect(() => {
    Promise.all([api<{ name: string; fields: ObjectField[] }>(`/objects/${objectId}?live=true`), editing ? api<{ items: QuickAction[] }>(`/objects/${objectId}/quick-actions`) : Promise.resolve(null)]).then(
      ([object, list]) => {
        setObjectName(object.name);
        setFields(object.fields);
        const action = list?.items.find((a) => a.id === actionId);
        if (!action) return;
        setLabel(action.label);
        setDescription(action.description);
        setIcon(action.icon);
        setProcessId(action.process_id);
        setProcessName(action.process_name);
        setParams(action.params);
        setVisibility(toFilterTree(action.visibility));
        setProblems(action.problems);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [objectId, actionId, editing]);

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
    // podpowiedź mapowania, gdy znane są już parametry nowego procesu
    void api<ProcessInfo>(`/objects/${objectId}/quick-actions/process/${id}`).then(
      (p) => setParams(guess(p.inputs, fields, objectId)),
      () => undefined,
    );
  };

  const setParam = (key: string, p: QuickParam | null) => setParams((all) => [...all.filter((x) => x.key !== key), ...(p ? [p] : [])]);

  const submit = async () => {
    if (!label.trim()) return setErrors([t("quick.no_label")]);
    if (!processId) return setErrors([t("quick.no_process")]);
    setBusy(true);
    try {
      const keys = new Set(process?.inputs.map((i) => i.key));
      const body = { label, description, icon, process_id: processId, params: params.filter((p) => keys.has(p.key)), visibility: pruneFilter(visibility) };
      await api(`/objects/${objectId}/quick-actions${editing ? `/${actionId}` : ""}`, { method: editing ? "PUT" : "POST", body });
      navigate(back, { replace: true });
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues.map((i) => i.message) : [];
      setErrors(issues.length ? issues : [humanMessage(e)]);
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}/quick-actions/${actionId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  return (
    <>
      <FormPage
        title={t(editing ? "quick.edit" : "quick.new")}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: objectName, to: back }]}
        cancelTo={back}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        extraActions={
          editing ? (
            <Button variant="ghost" aria-label={t("quick.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          ) : undefined
        }
        below={
          <>
            <Card title={t("quick.process")}>
              <PickerChoiceField label={t("quick.process")} labelHidden source={PROCESS_SOURCE} value={processId || null} currentLabel={process?.name ?? processName} onChange={pickProcess} modalOnly />
              {process && (
                <Link className="link inline-block text-sm" to={`/processes/${process.id}`}>
                  {t("quick.open_process")}
                </Link>
              )}
              {process && !process.published && <p className="text-sm text-warning">{t("quick.not_published")}</p>}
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
            <Card title={t("quick.visibility")} info={t("quick.visibility_hint")}>
              <FilterBuilder label={t("quick.visibility_when")} fields={fields.filter((f) => f.type !== "file")} value={visibility} onChange={setVisibility} renderValue={renderValue} valueText={valueText} recentKey={objectId} />
            </Card>
          </>
        }
      >
        {problems.length > 0 && (
          <Alert>
            <p>{t("quick.problems")}</p>
            <ul className="list-disc pl-5">
              {problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </Alert>
        )}
        <InputField label={t("quick.label")} translateRef={editing ? `objaction:${actionId}:label` : undefined} required maxLength={80} value={label} onChange={setLabel} />
        <InputField label={t("quick.description")} translateRef={editing ? `objaction:${actionId}:description` : undefined} maxLength={500} value={description} onChange={setDescription} />
        <IconPicker value={icon} onChange={setIcon} />
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("quick.delete_title")} message={t("quick.delete_confirm", { name: label })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
