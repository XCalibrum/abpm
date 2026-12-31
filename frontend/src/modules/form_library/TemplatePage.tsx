// SPDX-License-Identifier: LicenseRef-ABPM
import { Copy, Trash2, UsersRound } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, AutoSaveStatus, Button, Card, ConfirmDialog, InputField, LinkButton, Page, ShareDialog, Switch, Tabs, useAutoSave } from "@/modules/design_system";
import { cleanForm, emptyForm, FormBuilder, FormFill, formOf, problems, withPrefill, type Form, type FormField, type Values } from "@/modules/forms";
import { PresenceMark, SyncNotice, useTouched, useVersioned } from "@/modules/presence";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { fillable, keptValues, PALETTE, rekey, STORABLE, templateValues, type Template } from "./model";

type Tab = "data" | "fields";

/** To, co idzie do zapisu szablonu. */
function bodyOf(name: string, description: string, visibility: "private" | "public", form: Form, values: Values, savedKeys: ReadonlySet<string>) {
  const clean = cleanForm(form, savedKeys);
  return { name, description, visibility, form: clean, values: rekey(form, clean, templateValues(form, values)) };
}

function Editor({ template }: { template: Template | null }) {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const folder = params.get("folder");
  const back = template?.folder_id || folder ? `/forms?folder=${template?.folder_id ?? folder}` : "/forms";
  const [name, setName] = useState(template?.name ?? "");
  const [description, setDescription] = useState(template?.description ?? "");
  const [shared, setShared] = useState(template?.visibility === "public");
  const [form, setForm] = useState<Form>(() => (template ? formOf(template.form) : emptyForm()));
  const [values, setValues] = useState<Values>(() => (template ? withPrefill(formOf(template.form), template.values) : {}));
  const [savedKeys, setSavedKeys] = useState(() => new Set((template?.form.sections ?? []).flatMap((s) => s.fields).map((f) => f.key)));
  // nowy szablon zaczyna się od pól, istniejący od danych
  const [tab, setTab] = useState<Tab>(template ? "data" : "fields");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [sharing, setSharing] = useState(false);
  const touched = useTouched();
  const readOnly = template ? !template.can_edit : false;
  const accept = useRef<(next: unknown) => void>(() => undefined);
  const show = useCallback(
    (fresh: Template) => {
      const next = formOf(fresh.form);
      const filled = withPrefill(next, fresh.values);
      const keys = new Set(fresh.form.sections.flatMap((s) => s.fields).map((f) => f.key));
      // cudza wersja to nowy stan wyjściowy, nie odsyłamy jej
      accept.current(bodyOf(fresh.name.trim(), fresh.description, fresh.visibility === "public" ? "public" : "private", next, filled, keys));
      setName(fresh.name);
      setDescription(fresh.description);
      setShared(fresh.visibility === "public");
      setForm(next);
      setValues(filled);
      setSavedKeys(keys);
      setError(null);
      touched.reset();
    },
    [touched],
  );
  const sync = useVersioned<Template>({
    kind: "form_template",
    id: template?.id ?? null,
    load: () => api<Template>(`/form-templates/${template?.id}`),
    adopt: show,
    dirty: touched.dirty,
    onError: setError,
  });
  const { seen } = sync;
  useEffect(() => {
    if (template) seen(template);
  }, [template, seen]);
  const invalid = !name.trim() || problems(form).length > 0 || fillable(form).length === 0;

  const body = (templateName: string, visibility: "private" | "public") => bodyOf(templateName, description, visibility, form, values, savedKeys);
  const data = body(name.trim(), shared ? "public" : "private");
  const latest = useRef("");
  latest.current = JSON.stringify(data);
  const update = async () => {
    if (!template || invalid) return false;
    const sent = latest.current;
    setError(null);
    try {
      // `null` = konflikt zapisu, wybór pokazuje `SyncNotice`
      const saved = await sync.write((query) => api(`/form-templates/${template.id}${query}`, { method: "PUT", body: data }));
      if (saved === null) return false;
      if (latest.current === sent) touched.reset();
      return true;
    } catch (e) {
      setError(humanMessage(e));
      return false;
    }
  };
  const auto = useAutoSave(template && !readOnly ? data : null, update);
  accept.current = auto.accept;

  /** Zmiana pól: wartość usuniętego pola nie może przejść na nowe pole o tym samym kluczu. */
  const changeForm = (next: Form) => {
    setValues((v) => keptValues(form, next, v));
    setForm(next);
  };

  /** Stała wartość w oknie pola: ta sama, którą pokazuje zakładka z danymi. */
  const constValue = (field: FormField) => {
    if (!STORABLE.includes(field.type)) return null;
    const label = t("form.source.const");
    const only: FormField = { ...field, label, required: false, help: "", options: field.options.filter((o) => o.label.trim()) };
    return <FormFill form={{ sections: [{ title: "", columns: 1, fields: [only] }] }} values={values} onChange={setValues} label={label} />;
  };

  const run = async (action: () => Promise<unknown>, to: string) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      navigate(to, { replace: true });
    } catch (e) {
      setError(humanMessage(e));
      setBusy(false);
    }
  };

  const create = () =>
    run(async () => {
      const made = await api<Template>("/form-templates", { method: "POST", body: data });
      if (folder) await api(`/form-templates/${made.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
    }, back);

  const overwrite = async () => {
    if (await sync.rebase()) await auto.flush();
  };

  /** Cudzy publiczny szablon: własna prywatna kopia z tym, co widać na ekranie. */
  const copy = () => run(() => api("/form-templates", { method: "POST", body: body(`${name} ${t("forms_lib.copy_suffix")}`.slice(0, 120), "private") }), "/forms");

  return (
    <div {...touched.props}>
    <Page
      className="max-w-none"
      comments={template ? { kind: "form_template", id: template.id } : undefined}
      title={template ? name.trim() || template.name : t("forms_lib.new")}
      crumbs={[{ label: t("nav.forms"), to: back }]}
      actions={
        <>
          {template && <PresenceMark kind="form_template" id={template.id} />}
          {template && (
            <Button busy={busy} onClick={() => void copy()}>
              <Copy size={14} aria-hidden />
              {t("forms_lib.copy")}
            </Button>
          )}
          {template && !readOnly && (
            <Button variant="ghost" aria-label={t("common.delete")} title={t("common.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          )}
          {template ? (
            <AutoSaveStatus state={auto.state} onRetry={() => void auto.flush()} />
          ) : (
            <>
              <LinkButton to={back} replace variant="ghost">
                {t("common.cancel")}
              </LinkButton>
              <Button variant="primary" busy={busy} disabled={invalid} onClick={() => void create()}>
                {t("agent.create")}
              </Button>
            </>
          )}
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
      {!readOnly && (
        <Card title={t("forms_lib.section.basics")} collapseKey="forms_lib.sections.basics">
          <InputField label={t("forms_lib.name")} value={name} onChange={setName} required />
          <InputField label={t("forms_lib.description")} value={description} onChange={setDescription} />
          <Switch checked={shared} onChange={setShared} label={t("forms_lib.share")} />
          {template && !shared && (
            <Button onClick={() => void auto.flush().then(() => setSharing(true))}>
              <UsersRound size={14} aria-hidden />
              {t("forms_lib.share_people")}
            </Button>
          )}
        </Card>
      )}
      <div className="space-y-3">
        {!readOnly && (
          <Tabs<Tab>
            label={t("forms_lib.view")}
            value={tab}
            onChange={(next) => {
              // nowe pola mają od razu puste wartości, wpisane zostają
              if (next === "data") setValues((v) => ({ ...withPrefill(form, {}), ...v }));
              setTab(next);
            }}
            items={[
              { value: "fields", label: t("forms_lib.fields_tab") },
              { value: "data", label: t("forms_lib.data") },
            ]}
          />
        )}
        {!readOnly && tab === "fields" ? (
          <FormBuilder key={sync.epoch} form={form} onChange={changeForm} allowed={PALETTE} extra={constValue} editOnly />
        ) : (
          <Card>
            {fillable(form).length === 0 ? (
              <p className="text-sm text-muted">{t("forms_lib.no_fields")}</p>
            ) : (
              <FormFill form={form} values={values} onChange={setValues} label={t("forms_lib.data")} readOnly={readOnly} />
            )}
          </Card>
        )}
      </div>
      {template && sharing && <ShareDialog kind="form_template" id={template.id} open onOpenChange={setSharing} onChanged={async () => void (await sync.reload())} />}
      {template && (
        <ConfirmDialog
          open={deleting}
          onOpenChange={setDeleting}
          title={t("forms_lib.delete_title")}
          message={t("forms_lib.delete_confirm", { name: template.name })}
          confirmLabel={t("common.delete")}
          onConfirm={() => run(() => api(`/form-templates/${template.id}`, { method: "DELETE" }), back)}
        />
      )}
    </Page>
    </div>
  );
}

/** Szablon `/forms/new` i `/forms/:templateId`: nazwa, a niżej dane albo pola. */
export function TemplatePage() {
  const { templateId } = useParams();
  const [template, setTemplate] = useState<Template | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!templateId) return;
    setTemplate(null);
    api<Template>(`/form-templates/${templateId}`).then(setTemplate, (e: unknown) => setError(humanMessage(e)));
  }, [templateId]);
  if (error) return <Alert>{error}</Alert>;
  if (templateId && template?.id !== templateId) return null;
  return <Editor key={templateId ?? "new"} template={templateId ? template : null} />;
}
