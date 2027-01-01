// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import type { AuditInfo, VersionState } from "@/modules/design_system";
import { ArrowRightLeft, Database, Download, Shapes, Table2, Trash2, Workflow } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button, Card, ChoiceField, ChoiceList, ConfirmDialog, FormPage, InputField, LinkButton, VersionActions, VersionStatus, Segmented, Switch, TextArea, IconField, TileIcon, Editing } from "@/modules/design_system";
import { PresenceMark, SyncNotice, useTouched, useVersioned } from "@/modules/presence";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { allFields, FormBuilder, problems, slugify, type Form, type FormField, type Values } from "@/modules/forms";
import { AdvancedOnly, useAdvancedView } from "@/modules/shell";
import { EXTERNAL_TYPES, useSourceColumns, type External, type SourceColumn } from "./external";
import { ExternalChangesCard } from "./ExternalChangesCard";
import { ExternalSourceCard } from "./ExternalSourceCard";
import { ObjectApiCard } from "./ObjectApiCard";
import { QuickActionsCard } from "./QuickActionsCard";
import { RecordTriggersCard } from "./RecordTriggersCard";
import { useRelatedBlocks } from "./RelatedBlocks";
import { fromForm, toForm } from "./builder";
import type { ObjectSection } from "./layout";
import { RecordLayoutsCard } from "./RecordLayoutsCard";
import { FIELD_TYPES, NOT_UNIQUE, type ObjectField, type ObjectFieldType } from "./ObjectsPage";
import { RecordFields } from "./RecordFields";
import { RecordTypesCard, ValidationRulesCard, ValueListsCard, ValueListLink } from "./ValueRulesCards";

const BASE = "/config/objects";

interface ObjectDetail extends AuditInfo, VersionState {
  id: string;
  key?: string;
  name: string;
  description: string;
  folder_id?: string | null;
  fields: ObjectField[];
  sections?: ObjectSection[] | null;
  api_enabled?: boolean;
  external?: External | null;
  visibility?: "private" | "public";
  editable?: boolean;
}

/**
 * ApiName: klucz techniczny. Przed pierwszym zapisem do czasu ręcznej zmiany wylicza się z nazwy lub etykiety.
 * Pole obiektu (`locked`) po zapisie jest tylko do odczytu, bo pod jego kluczem leżą dane rekordów.
 * ApiName obiektu można zmienić także później (dawny klucz nadal rozpoznają pakiety i pliki stron).
 */
function ApiName({ value, locked, onChange, error }: { value: string; locked: boolean; onChange?: (v: string) => void; error?: string }) {
  const t = useT();
  if (locked) {
    return (
      <div className="flex items-baseline gap-2 text-xs text-muted">
        <span>{t("obj.api_name")}</span>
        <code className="font-mono text-text">{value}</code>
      </div>
    );
  }
  return <InputField label={t("obj.api_name")} value={value} onChange={(v) => onChange?.(v.toLowerCase().replace(/[^a-z0-9_]/g, ""))} error={error} />;
}

/** Ustawienia pola obiektu w oknie kreatora: ApiName, typ, cel odwołania i flagi. */
function FieldSettings({ field, onChange, objectId, columns }: { field: FormField; onChange: (patch: Partial<FormField>) => void; objectId?: string; /** obiekt zewnętrzny: kolumny źródła do wyboru */ columns?: SourceColumn[] }) {
  const t = useT();
  const type = field.type as ObjectFieldType;
  const [targets, setTargets] = useState<{ id: string; name: string }[]>([]);
  useEffect(() => {
    if (type !== "reference") return;
    api<{ items: { id: string; name: string }[] }>("/objects?limit=100").then((r) => setTargets(r.items), () => setTargets([]));
  }, [type]);
  const setType = (next: ObjectFieldType) =>
    onChange({
      type: next,
      confidential: next === "file" || next === "reference" ? false : field.confidential,
      ref_object: next === "reference" ? field.ref_object : "",
      unique: NOT_UNIQUE.includes(next) ? false : field.unique,
      filterable: next === "file" ? false : field.filterable,
    });
  const column = columnOf(field);
  // typ obiektu jest polem systemowym: bez ApiName i zmiany rodzaju, wartości i flagi ma na swojej stronie
  if ((field as unknown as ObjectField).record_type)
    return (
      <div className="flex flex-wrap gap-2">
        {objectId && (
          <>
            <LinkButton to={`${BASE}/${objectId}/types`} variant="ghost">
              <Shapes size={14} aria-hidden />
              {t("obj.types.title")}
            </LinkButton>
            <ValueListLink to={`${BASE}/${objectId}/fields/${field.key}/flow`} icon={Workflow} text={t("obj.lists.flow")} defined={!!(field as unknown as ObjectField).transitions?.edges.length} />
          </>
        )}
      </div>
    );
  return (
    <>
      {columns && (
        <div className="space-y-1">
          <p className="text-sm text-muted">{t("obj.ext.column")}</p>
          <ChoiceField modal label={t("obj.ext.column")} buttonLabel={column || t("obj.ext.column_pick")} value={column || null} onChange={(next) => onChange({ column: next } as Partial<FormField>)} choices={columns.map((c) => ({ value: c.name, label: c.name, detail: c.type }))} />
        </div>
      )}
      <AdvancedOnly>
        <ApiName value={field.saved ? field.key : (field.api_key ?? slugify(field.label, "pole"))} locked={!!field.saved} onChange={(api_key) => onChange({ api_key })} />
      </AdvancedOnly>
      <Segmented<ObjectFieldType> label={t("obj.field_type")} value={type} onChange={setType} options={(columns ? EXTERNAL_TYPES : FIELD_TYPES).map((v) => ({ value: v, label: t(`obj.type.${v}`) }))} />
      {type === "date" && (
        <Segmented<"date" | "datetime" | "time"> label={t("form.date.format")} value={field.date_format ?? "date"} onChange={(date_format) => onChange({ date_format })} options={(["date", "datetime", "time"] as const).map((v) => ({ value: v, label: t(`form.date.format.${v}`) }))} />
      )}
      {objectId && field.saved && (type === "choice" || type === "multi") && (
        <div className="flex flex-wrap gap-2">
          {type === "choice" && <ValueListLink to={`${BASE}/${objectId}/fields/${field.key}/flow`} icon={Workflow} text={t("obj.lists.flow")} defined={!!(field as unknown as ObjectField).transitions?.edges.length} />}
          <ValueListLink to={`${BASE}/${objectId}/fields/${field.key}/values`} icon={ArrowRightLeft} text={t("obj.lists.dep")} defined={!!(field as unknown as ObjectField).controlled_by} />
        </div>
      )}
      {type === "reference" && (
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm text-muted">{t("obj.field.ref_object")}</legend>
          <ChoiceList label={t("obj.field.ref_object")} value={field.ref_object || null} onChange={(ref_object) => onChange({ ref_object })} choices={targets.map((o) => ({ value: o.id, label: o.name }))} />
        </fieldset>
      )}
      <div className="flex flex-wrap gap-x-5 gap-y-1">
        <Switch checked={field.required} onChange={(required) => onChange({ required })} label={t("obj.field_required")} />
        {!columns && <Switch checked={!!field.unique} onChange={(unique) => onChange({ unique })} label={t("obj.field_unique")} disabled={NOT_UNIQUE.includes(type) || !!field.confidential} />}
        {!columns && <Switch checked={!!field.filterable} onChange={(filterable) => onChange({ filterable })} label={t("obj.field_filterable")} disabled={type === "file" || !!field.confidential} />}
        <Switch checked={!!field.confidential} onChange={(confidential) => onChange({ confidential, ...(confidential ? { unique: false, filterable: false } : {}) })} label={t("obj.field_confidential")} disabled={type === "file" || type === "reference"} />
      </div>
      <p className="text-xs text-muted">{t(field.confidential ? "obj.field_confidential_on" : "obj.field_confidential_hint")}</p>
    </>
  );
}

/** Kolumna źródła pola obiektu zewnętrznego (w kreatorze pole niesie ją dalej bez zmian). */
const columnOf = (field: FormField): string => (field as { column?: string }).column ?? "";

/** Podgląd: ten sam formularz rekordu co w Danych obiektu. */
function RecordPreview({ form }: { form: Form }) {
  const t = useT();
  const [values, setValues] = useState<Values>({});
  const { fields, sections } = useMemo(() => fromForm(form, (n) => String(n), true), [form]);
  return <RecordFields fields={fields} sections={sections} values={values} onChange={setValues} label={t("form.fill")} />;
}

const FLAGS: { key: "unique" | "filterable"; label: string }[] = [
  { key: "unique", label: "obj.field_unique" },
  { key: "filterable", label: "obj.field_filterable" },
];

/**
 * Obiekt (`/config/objects/new`, `/config/objects/:id`): nazwa i opis, a pod nimi ten sam kreator formularza co
 * w zadaniu procesu (paleta, sekcje z kolumnami, przeciąganie, podgląd). Klucze pól nadaje serwer z etykiet.
 */
export function ObjectFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { advanced } = useAdvancedView();
  const { objectId = "new" } = useParams();
  const [params] = useSearchParams();
  const editing = objectId !== "new";
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [apiName, setApiName] = useState("");
  const [keyEdited, setKeyEdited] = useState(false);
  const [form, setForm] = useState<Form>(() => toForm([], null));
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [audit, setAudit] = useState<ObjectDetail | null>(null);
  const touched = useTouched();
  const show = useCallback((o: ObjectDetail) => {
    setAudit(o);
    setName(o.name);
    setApiName(o.key ?? "");
    setDescription(o.description);
    setForm(toForm(o.fields, o.sections));
    setIssues([]);
    setErrors([]);
    touched.reset();
  }, [touched]);
  const sync = useVersioned<ObjectDetail>({
    kind: "object",
    id: editing ? objectId : null,
    load: () => api<ObjectDetail>(`/objects/${objectId}`),
    adopt: show,
    dirty: touched.dirty,
    same: setAudit,
    onError: (message) => setErrors([message]),
  });
  const { seen } = sync;
  useEffect(() => {
    if (!editing) return;
    api<ObjectDetail>(`/objects/${objectId}`).then(
      (o) => {
        seen(o);
        show(o);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, objectId, seen, show]);

  const { related, dialogs } = useRelatedBlocks(editing ? objectId : null);
  const external = audit?.external ?? null;
  const columns = useSourceColumns(audit?.editable === false ? null : external);

  const folder = params.get("folder") ?? audit?.folder_id ?? null;
  const back = folder ? `${BASE}?folder=${folder}` : BASE;
  const submit = async () => {
    const found = problems(form)[0];
    if (found) {
      const label = form.sections[found.pos.s]?.fields[found.pos.f]?.label || t("form.field.default_label");
      setErrors([`${label}: ${t(`form.problem.${found.code}`)}`]);
      return false;
    }
    const unbound = external && allFields(form).find((f) => f.type !== "image" && !f.saved && !columnOf(f));
    if (unbound) {
      setErrors([`${unbound.label}: ${t("obj.ext.column_pick")}`]);
      return false;
    }
    const titles = form.sections.map((s) => s.title.trim()).filter(Boolean);
    if (new Set(titles).size !== titles.length) {
      setErrors([t("obj.section.duplicate")]);
      return false;
    }
    setBusy(true);
    setIssues([]);
    setErrors([]);
    try {
      const { fields, sections } = fromForm(form, (n) => t("obj.section.default", { n }));
      const body = { name, description, fields, sections, ...((editing || keyEdited) && apiName ? { key: apiName } : {}) };
      if (editing) {
        const saved = await sync.write((query) => api<ObjectDetail>(`/objects/${objectId}${query}`, { method: "PUT", body }));
        if (!saved) return false;
        setAudit(saved);
        touched.reset();
      } else {
        const created = await api<{ id: string }>("/objects", { method: "POST", body });
        if (folder) await api(`/objects/${created.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
        navigate(back, { replace: true });
      }
      return true;
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const overwrite = async () => {
    if (await sync.rebase()) await submit();
  };
  useAssistantForm({
    saves: editing,
    fields: [
      textField("name", t("obj.name"), name, setName, { required: true }),
      textField("description", t("obj.description"), description, setDescription),
    ],
  });
  const remove = async () => {
    try {
      await api(`/objects/${objectId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  /** Błąd serwera przy polu: `fields.N` to pozycja pola w kolejności wysłanej, czyli kolejności na płótnie. */
  const issueAt = (field: FormField) => {
    const i = allFields(form).findIndex((f) => f.key === field.key);
    return issues.find((x) => x.path === `fields.${i}` || (x.path ?? "").startsWith(`fields.${i}.`))?.message;
  };
  const detail = (f: FormField) => (
    <>
      {external && f.type !== "image" && (
        <span className={`hidden min-w-0 truncate text-xs sm:inline ${f.saved || columnOf(f) ? "text-muted" : "text-danger"}`}>· {columnOf(f) || (f.saved ? f.key : t("obj.ext.column_pick"))}</span>
      )}
      {FLAGS.filter((x) => f[x.key]).map((x) => (
        <span key={x.key} className="hidden shrink-0 text-xs text-muted sm:inline">· {t(x.label)}</span>
      ))}
      {!(f as unknown as ObjectField).record_type && (
        <AdvancedOnly inline>
          <code className="truncate font-mono text-xs" title={t("obj.api_name")}>{f.saved ? f.key : (f.api_key ?? slugify(f.label, "pole"))}</code>
        </AdvancedOnly>
      )}
    </>
  );

  // cudzy obiekt (udostępniony albo publiczny): podgląd pól i przejście do danych, bez zmian definicji
  if (audit?.editable === false) {
    return (
      <FormPage
        title={audit.name}
        audit={audit}
        cardTitle={t("obj.basics")}
        collapseKey="object.basics"
        crumbs={[{ label: t("nav.objects"), to: BASE }]}
        cancelTo={back}
        autoSave={null}
        onSubmit={() => true}
        below={
          <Card title={t("obj.fields")} collapseKey="object.fields">
            <RecordFields fields={audit.fields} sections={audit.sections} values={{}} onChange={() => undefined} readOnly label={audit.name} />
          </Card>
        }
        extraActions={
          <LinkButton to={`${BASE}/${objectId}/data`} variant="ghost">
            <Table2 size={14} aria-hidden />
            {t("obj.data")}
          </LinkButton>
        }
      >
        <p className="text-sm text-muted">{t("obj.read_only")}</p>
        {audit.description && <p className="text-sm">{audit.description}</p>}
      </FormPage>
    );
  }

  return (
    <>
      <div {...touched.props}>
      <FormPage
        title={editing ? name || "…" : t("obj.new")}
        audit={audit ?? undefined}
        cardTitle={t("obj.basics")}
        collapseKey="object.basics"
        crumbs={[{ label: t("nav.objects"), to: BASE }]}
        cancelTo={back}
        onSubmit={submit}
        autoSave={editing ? (audit?.id === objectId ? [name, description, apiName, form] : null) : undefined}
        submitLabel={editing ? undefined : t("agent.create")}
        busy={busy}
        errors={errors}
        below={
          // po wczytaniu: kreator zapamiętuje wtedy zapisane klucze opcji
          (!editing || audit) && (
            <>
              {external && <ExternalSourceCard objectId={objectId} external={external} columns={columns} onSaved={(next) => setAudit((now) => now && { ...now, external: next })} />}
              <FormBuilder
                key={sync.epoch}
                allowed={external ? [...EXTERNAL_TYPES, "image"] : undefined}
                translateScope={editing ? `object:${objectId}` : undefined}
                form={form}
                onChange={setForm}
                record={{ settings: (field, patch) => <FieldSettings field={field} onChange={patch} objectId={editing ? objectId : undefined} columns={external ? columns : undefined} />, preview: () => <RecordPreview form={form} />, error: issueAt, detail, showKeys: advanced, related }}
              />
              {dialogs}
              {editing && audit && <ValueListsCard objectId={objectId} fields={audit.fields} />}
              {editing && audit && !external && <RecordTypesCard objectId={objectId} fields={audit.fields} />}
              {editing && <ValidationRulesCard objectId={objectId} />}
              {editing && <RecordLayoutsCard objectId={objectId} />}
              {editing && <QuickActionsCard objectId={objectId} />}
              {editing && audit && !external && <RecordTriggersCard objectId={objectId} />}
              {editing && audit && external && <ExternalChangesCard objectId={objectId} external={external} fields={audit.fields} onSaved={(next) => setAudit((now) => now && { ...now, external: next })} />}
              {editing && audit?.key && !external && <ObjectApiCard objectId={objectId} objectKey={audit.key} enabled={!!audit.api_enabled} published={audit.published_version != null} />}
            </>
          )
        }
        extraActions={
          editing ? (
            <>
              <PresenceMark kind="object" id={objectId} />
              {audit && <VersionActions apiBase={`/objects/${objectId}`} uiBase={`${BASE}/${objectId}`} state={audit} onChanged={() => window.location.reload()} />}
              {audit && !external && <a href={`/api/objects/${objectId}/export`} download={`${name || "obiekt"}.json`} className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
                <Download size={14} aria-hidden />
                {t("obj.export_def")}
              </a>}
              <LinkButton to={`${BASE}/${objectId}/data`} variant="ghost">
                <Table2 size={14} aria-hidden />
                {t("obj.data")}
              </LinkButton>
              <Editing><Button variant="ghost" aria-label={t("obj.delete")} onClick={() => setDeleting(true)}>
                <Trash2 size={14} aria-hidden />
              </Button></Editing>
            </>
          ) : undefined
        }
      >
        <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
        {audit && <VersionStatus state={audit} />}
        <InputField label={t("obj.name")} translateRef={editing ? `object:${objectId}:name` : undefined} value={name} onChange={setName} required error={issues.find((x) => x.path === "name")?.message} />
        {editing && <IconField owner={{ kind: "object", id: objectId }} fallback={<TileIcon icon={Database} />} />}
        <AdvancedOnly>
          <ApiName
            value={editing || keyEdited ? apiName : slugify(name, "obiekt")}
            locked={false}
            onChange={(v) => {
              setKeyEdited(true);
              setApiName(v);
            }}
            error={issues.find((x) => x.path === "key")?.message}
          />
          {editing && <p className="text-xs text-muted">{t("obj.api_name.hint")}</p>}
        </AdvancedOnly>
        <TextArea label={t("obj.description")} translateRef={editing ? `object:${objectId}:description` : undefined} value={description} onChange={setDescription} rows={2} />
      </FormPage>
      </div>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.delete_title")} message={t("obj.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
