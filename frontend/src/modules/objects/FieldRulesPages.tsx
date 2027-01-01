// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Podstrony list wyboru obiektu: przejścia wartości (`/fields/:fieldKey/flow`), lista zależna
 * (`/fields/:fieldKey/values`) i typy obiektu (`/types`). Zapisują szkic pól, więc działają po publikacji.
 */
import { Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button, Card, ChoiceField, ConfirmDialog, Editing, FormPage, InputField, Segmented, Switch, useReadOnly, VersionActions, type VersionState } from "@/modules/design_system";
import { fieldRef, slugify } from "@/modules/forms";
import { PresenceMark, SyncNotice, useTouched, useVersioned } from "@/modules/presence";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { FlowBoard, NO_FLOW } from "./FlowBoard";
import type { ObjectSection } from "./layout";
import type { ObjectField, ObjectOption } from "./ObjectsPage";
import { canControl } from "./valueRules";
import { ValuePools } from "./ValuePools";

const BASE = "/config/objects";
const TYPE_KEY = "object_type";

interface Draft extends VersionState {
  id: string;
  name: string;
  description: string;
  fields: ObjectField[];
  sections?: ObjectSection[] | null;
  revision?: string;
  editable?: boolean;
}

/** Szkic pól obiektu z samoczynnym zapisem i ochroną przed nadpisaniem cudzych zmian. */
function useDraft(objectId: string) {
  const [object, setObject] = useState<Draft | null>(null);
  const [fields, setFields] = useState<ObjectField[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const touched = useTouched();
  const show = useCallback(
    (o: Draft) => {
      setObject(o);
      setFields(o.fields);
      setErrors([]);
      touched.reset();
    },
    [touched],
  );
  const load = useCallback(() => api<Draft>(`/objects/${objectId}`), [objectId]);
  const sync = useVersioned<Draft>({ kind: "object", id: objectId, load, adopt: show, dirty: touched.dirty, same: setObject, onError: (message) => setErrors([message]) });
  const { seen } = sync;
  useEffect(() => {
    load().then(
      (o) => {
        seen(o);
        show(o);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [load, seen, show]);

  const save = async (next: ObjectField[] = fields) => {
    if (!object) return false;
    setBusy(true);
    setErrors([]);
    try {
      const body = { name: object.name, description: object.description, fields: next, ...(object.sections ? { sections: object.sections } : {}) };
      const saved = await sync.write((query) => api<Draft>(`/objects/${objectId}${query}`, { method: "PUT", body }));
      if (!saved) return false;
      setObject(saved);
      touched.reset();
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  /** zmiana jednego pola szkicu */
  const patch = (key: string, change: Partial<ObjectField>) => setFields((now) => now.map((f) => (f.key === key ? { ...f, ...change } : f)));
  return { object, fields, setFields, patch, save, errors, busy, sync, touched };
}

function DraftPage({ objectId, draft, title, children, below, extra, bare }: { objectId: string; draft: ReturnType<typeof useDraft>; title: string; children: ReactNode; below?: ReactNode; extra?: ReactNode; /** bez karty nad `below`, gdy nie ma w niej pól */ bare?: boolean }) {
  const t = useT();
  const { object, fields, sync, touched } = draft;
  const back = `${BASE}/${objectId}`;
  const overwrite = async () => {
    if (await sync.rebase()) await draft.save();
  };
  return (
    <div {...touched.props}>
      <FormPage
        title={title}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: object?.name ?? "…", to: back }]}
        cancelTo={back}
        onSubmit={() => draft.save()}
        autoSave={object && object.editable !== false ? fields : null}
        busy={draft.busy}
        errors={draft.errors}
        extraActions={
          <>
            <PresenceMark kind="object" id={objectId} />
            {object && <VersionActions apiBase={`/objects/${objectId}`} uiBase={back} state={object} onChanged={() => window.location.reload()} />}
            {extra}
          </>
        }
        below={object && below}
        sections={bare}
      >
        <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
        {object && children}
      </FormPage>
    </div>
  );
}

const Missing = () => <p className="text-sm text-danger">{useT()("obj.flow.missing")}</p>;

export function FieldFlowPage() {
  const { objectId = "", fieldKey = "" } = useParams();
  return <FlowEditor key={`${objectId}/${fieldKey}`} objectId={objectId} fieldKey={fieldKey} />;
}

function FlowEditor({ objectId, fieldKey }: { objectId: string; fieldKey: string }) {
  const t = useT();
  const draft = useDraft(objectId);
  const readOnly = useReadOnly() || draft.object?.editable === false;
  const field = draft.fields.find((f) => f.key === fieldKey && f.type === "choice");
  const flow = field?.transitions ?? NO_FLOW;
  const outside = field && flow.edges.length ? field.options.filter((o) => !flow.start.includes(o.key) && !flow.edges.some((e) => e.source === o.key || e.target === o.key)) : [];
  return (
    <DraftPage
      objectId={objectId}
      draft={draft}
      bare
      title={field ? t("obj.flow.title", { name: field.label }) : "…"}
      below={
        field && (
          <Card title={t("obj.flow.diagram")} info={t("obj.flow.hint")} collapseKey="object.flow">
            <FlowBoard options={field.options} flow={flow} readOnly={readOnly} onChange={(transitions) => draft.patch(field.key, { transitions })} />
          </Card>
        )
      }
    >
      {!field && <Missing />}
      {outside.length > 0 && (
        <p role="status" className="text-sm text-warning">
          {t("obj.flow.outside", { names: outside.map((o) => o.label).join(", ") })}
        </p>
      )}
    </DraftPage>
  );
}

export function FieldValuesPage() {
  const { objectId = "", fieldKey = "" } = useParams();
  return <DependencyEditor key={`${objectId}/${fieldKey}`} objectId={objectId} fieldKey={fieldKey} />;
}

function DependencyEditor({ objectId, fieldKey }: { objectId: string; fieldKey: string }) {
  const t = useT();
  const draft = useDraft(objectId);
  const readOnly = useReadOnly() || draft.object?.editable === false;
  const field = draft.fields.find((f) => f.key === fieldKey && (f.type === "choice" || f.type === "multi") && !f.record_type);
  const ctrl = field ? draft.fields.find((f) => f.key === field.controlled_by) : undefined;
  const choices = field ? [{ value: "", label: t("obj.dep.none") }, ...draft.fields.filter((f) => canControl(draft.fields, field, f)).map((f) => ({ value: f.key, label: f.label }))] : [];
  return (
    <DraftPage
      objectId={objectId}
      draft={draft}
      title={field ? t("obj.dep.title", { name: field.label }) : "…"}
      below={
        field &&
        ctrl && (
          <Card title={t("obj.dep.values", { name: ctrl.label })} info={t("obj.dep.hint")} collapseKey="object.dependency">
            <ValuePools
              valuesLabel={field.label}
              values={field.options}
              pools={ctrl.options}
              assigned={(pool) => field.dependency?.[pool] ?? []}
              onChange={(pool, next) => draft.patch(field.key, { dependency: { ...field.dependency, [pool]: next } })}
              readOnly={readOnly}
            />
          </Card>
        )
      }
    >
      {!field && <Missing />}
      {field && (
        <fieldset className="space-y-1">
          <legend className="text-sm text-muted">{t("obj.dep.controlling")}</legend>
          <ChoiceField label={t("obj.dep.controlling")} value={field.controlled_by ?? ""} choices={choices} onChange={(key) => !readOnly && key !== (field.controlled_by ?? "") && draft.patch(field.key, { controlled_by: key, dependency: {} })} />
        </fieldset>
      )}
      {ctrl && !Object.values(field!.dependency ?? {}).some((v) => v.length) && <p className="text-sm text-muted">{t("obj.dep.off")}</p>}
    </DraftPage>
  );
}

/** Klucz nowego typu z nazwy, inny niż już zajęte. */
function typeKey(label: string, taken: ObjectOption[]): string {
  const base = slugify(label, "typ");
  let key = base;
  for (let n = 2; taken.some((o) => o.key === key); n++) key = `${base}_${n}`;
  return key;
}

export function RecordTypesPage() {
  const { objectId = "" } = useParams();
  return <TypesEditor key={objectId} objectId={objectId} />;
}

function TypesEditor({ objectId }: { objectId: string }) {
  const t = useT();
  const navigate = useNavigate();
  const draft = useDraft(objectId);
  const readOnly = useReadOnly() || draft.object?.editable === false;
  const field = draft.fields.find((f) => f.record_type);
  const [label, setLabel] = useState("");
  const [first, setFirst] = useState("");
  const [added, setAdded] = useState("");
  const [shownList, setShownList] = useState("");
  const [removing, setRemoving] = useState(false);
  const lists = draft.fields.filter((f) => (f.type === "choice" || f.type === "multi") && !f.record_type);
  const list = lists.find((f) => f.key === shownList) ?? lists[0];
  const defaultLabel = t("obj.types.default_label");

  const create = async () => {
    const name = first.trim();
    if (!name) return;
    const type: ObjectField = { key: TYPE_KEY, label: label.trim() || defaultLabel, type: "choice", required: false, unique: false, filterable: true, options: [{ key: typeKey(name, []), label: name }], section: draft.fields[0]?.section ?? "", record_type: true, type_values: {} };
    const next = [type, ...draft.fields];
    if (await draft.save(next)) draft.setFields(next);
  };
  const addType = () => {
    const name = added.trim();
    if (!field || !name || field.options.some((o) => o.label === name)) return;
    draft.patch(field.key, { options: [...field.options, { key: typeKey(name, field.options), label: name }] });
    setAdded("");
  };
  const narrow = (type: string, key: string, values: string[] | null) => {
    if (!field) return;
    const entry = { ...field.type_values?.[type] };
    if (values === null) delete entry[key];
    else entry[key] = values;
    draft.patch(field.key, { type_values: { ...field.type_values, [type]: entry } });
  };
  const remove = async () => {
    setRemoving(false);
    const next = draft.fields.filter((f) => !f.record_type);
    if (await draft.save(next)) navigate(`${BASE}/${objectId}`, { replace: true });
  };

  return (
    <>
      <DraftPage
        objectId={objectId}
        draft={draft}
        title={t("obj.types.title")}
        extra={
          field && (
            <Editing>
              <Button variant="ghost" aria-label={t("obj.types.remove_all")} title={t("obj.types.remove_all")} onClick={() => setRemoving(true)}>
                <Trash2 size={14} aria-hidden />
              </Button>
            </Editing>
          )
        }
        below={
          field && (
            <>
              <Card title={t("obj.types.list")} collapseKey="object.types.list">
                <ul className="space-y-2">
                  {field.options.map((o, i) => (
                    <li key={o.key} className="flex items-end gap-2">
                      <InputField className="min-w-0 flex-1" label={t("obj.types.name", { n: i + 1 })} translateRef={fieldRef(`object:${objectId}`, field.key, `o:${o.key}`)} value={o.label} onChange={(v) => draft.patch(field.key, { options: field.options.map((x) => (x.key === o.key ? { ...x, label: v } : x)) })} />
                      <Editing>
                        <Button variant="ghost" aria-label={t("obj.types.remove", { name: o.label })} disabled={field.options.length === 1} onClick={() => draft.patch(field.key, { options: field.options.filter((x) => x.key !== o.key) })}>
                          <Trash2 size={14} aria-hidden />
                        </Button>
                      </Editing>
                    </li>
                  ))}
                </ul>
                <Editing>
                  <form
                    className="mt-3 flex items-end gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      addType();
                    }}
                  >
                    <InputField className="min-w-0 flex-1" label={t("obj.types.new")} value={added} onChange={setAdded} />
                    <Button type="submit" disabled={!added.trim()}>
                      <Plus size={14} aria-hidden />
                      {t("obj.types.add")}
                    </Button>
                  </form>
                </Editing>
              </Card>
              <Card title={t("obj.types.values")} info={t("obj.types.values_hint")} collapseKey="object.types.values">
                {!list ? (
                  <p className="text-sm text-muted">{t("obj.types.no_lists")}</p>
                ) : (
                  <div className="space-y-3">
                    <Segmented label={t("obj.types.list_field")} value={list.key} onChange={setShownList} options={lists.map((f) => ({ value: f.key, label: f.label }))} />
                    <ValuePools
                      valuesLabel={list.label}
                      values={list.options}
                      pools={field.options}
                      assigned={(type) => field.type_values?.[type]?.[list.key] ?? list.options.map((o) => o.key)}
                      narrowed={(type) => field.type_values?.[type]?.[list.key] !== undefined}
                      onChange={(type, values) => narrow(type, list.key, values)}
                      onReset={(type) => narrow(type, list.key, null)}
                      readOnly={readOnly}
                    />
                  </div>
                )}
              </Card>
            </>
          )
        }
      >
        {field ? (
          <>
            <InputField label={t("obj.types.label")} translateRef={`object:${objectId}:f:${field.key}:label`} value={field.label} onChange={(v) => draft.patch(field.key, { label: v })} required />
            <Switch checked={field.required} onChange={(required) => draft.patch(field.key, { required })} label={t("obj.types.required")} />
            {field.required && (
              <div className="space-y-1">
                <p className="text-sm text-muted">{t("obj.types.default")}</p>
                <ChoiceField modal label={t("obj.types.default")} value={field.options.some((o) => o.key === field.default_type) ? field.default_type! : (field.transitions?.start[0] ?? field.options[0]?.key ?? null)} onChange={(default_type) => draft.patch(field.key, { default_type })} choices={field.options.filter((o) => !field.transitions?.start.length || field.transitions.start.includes(o.key)).map((o) => ({ value: o.key, label: o.label }))} />
              </div>
            )}
          </>
        ) : (
          <Editing>
            <div className="space-y-3">
              <InputField label={t("obj.types.label")} value={label} onChange={setLabel} placeholder={defaultLabel} />
              <InputField label={t("obj.types.first")} value={first} onChange={setFirst} />
              <Button variant="primary" onClick={() => void create()} disabled={!first.trim() || draft.busy}>
                {t("obj.types.create")}
              </Button>
            </div>
          </Editing>
        )}
      </DraftPage>
      <ConfirmDialog open={removing} onOpenChange={setRemoving} title={t("obj.types.remove_all")} message={t("obj.types.remove_confirm")} confirmLabel={t("common.delete")} onConfirm={() => void remove()} />
    </>
  );
}
