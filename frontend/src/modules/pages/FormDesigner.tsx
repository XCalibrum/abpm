// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Formularz na stronie jak w kreatorze: pola obiektu w sekcjach i kolumnach, przeciąganie, dodawanie z listy pól
 * i ukrywanie, własne etykiety i podpowiedzi. Start od układu obiektu albo szablonu z biblioteki.
 */
import { FileText, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Card, InputField, ProgressIndicator } from "@/modules/design_system";
import { TemplatePicker, type Template } from "@/modules/form_library";
import { FormBuilder, type Form, type Values } from "@/modules/forms";
import { RecordFields } from "@/modules/objects/RecordFields";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { LayoutField } from "./EmbedSettings";
import { designOf, fieldsOf, fromTemplate, sectionsOf, startSections, type DesignField, type DesignObject } from "./formDesign";
import type { Component } from "./pagesApi";

type Patch = (patch: Partial<Component>) => void;

const NO_OPTIONS = {};

function Preview({ form, object }: { form: Form; object: DesignObject }) {
  const t = useT();
  const [values, setValues] = useState<Values>({});
  const sections = sectionsOf(form);
  // tytuł wskazuje sekcję pola, więc powtórzone (także puste) dostają niewidoczne dopełnienie
  const titles = sections.map((s, i) => s.title + "\u200b".repeat(sections.slice(0, i).filter((x) => x.title === s.title).length));
  const fields = sections.flatMap((s, i) =>
    s.fields.flatMap((item) => {
      const f = object.fields.find((x) => x.key === item.key);
      return f ? [{ ...f, label: item.label || f.label, help: item.help, section: titles[i] }] : [];
    }),
  );
  return <RecordFields fields={fields} sections={sections.map((s, i) => ({ ...s, title: titles[i]! }))} values={values} onChange={setValues} label={t("form.fill")} refOptions={NO_OPTIONS} />;
}

function Designer({ pageId, c, object, onChange }: { pageId?: string; c: Component; object: DesignObject; onChange: Patch }) {
  const t = useT();
  const own = (c.sections?.length ?? 0) > 0;
  const initial = () => designOf(own ? c.sections! : startSections(object, c), object.fields);
  const [form, setForm] = useState<Form>(initial);
  /** nowy numer = układ zaczęty od nowa (powrót, szablon, inny układ obiektu) */
  const [round, setRound] = useState(0);
  const [picking, setPicking] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const palette = useMemo(() => fieldsOf(object.fields), [object]);
  const scope = pageId ? `page:${pageId}:c:${c.id}` : undefined;

  const change = (next: Form) => {
    setForm(next);
    onChange({ sections: sectionsOf(next), layout: "", columns: [] });
  };
  const followObject = (layout: string) => {
    onChange({ sections: [], layout, columns: [] });
    setForm(designOf(startSections(object, { layout, columns: [] }), object.fields));
    setRound((n) => n + 1);
    setNote(null);
  };
  const takeTemplate = async (id: string) => {
    setPicking(false);
    setError(null);
    try {
      const template = await api<Template>(`/form-templates/${id}`);
      const found = fromTemplate(template.form, object.fields);
      if (found.matched === 0) return setNote(t("pages.design.template_none"));
      change(designOf(found.sections, object.fields));
      setRound((n) => n + 1);
      setNote(t("pages.design.template_done", { n: found.matched, total: found.total }));
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const placed = new Set(form.sections.flatMap((s) => s.fields.map((f) => f.key)));
  const missing = (c.form_mode ?? "create") === "create" ? object.fields.filter((f) => f.required && !placed.has(f.key)) : [];

  return (
    <>
      <Card title={t("pages.design.start")} collapseKey="page.form.start">
        <div className="space-y-3">
          <div className="flex flex-wrap items-end gap-3">
            {own ? (
              <>
                <span className="self-center text-sm">{t("pages.design.own")}</span>
                <Button onClick={() => followObject("")}>
                  <RotateCcw size={14} aria-hidden />
                  {t("pages.design.reset")}
                </Button>
              </>
            ) : (
              <>
                <span className="self-center text-sm">{t("pages.design.object_layout")}</span>
                <LayoutField objectId={c.object_id} value={c.layout ?? ""} onChange={followObject} />
              </>
            )}
            <Button onClick={() => setPicking(true)}>
              <FileText size={14} aria-hidden />
              {t("pages.design.template")}
            </Button>
          </div>
          {note && (
            <p role="status" className="text-sm text-muted">
              {note}
            </p>
          )}
          {error && <Alert>{error}</Alert>}
          {missing.length > 0 && <p className="text-sm text-warning">{t("pages.design.required_missing", { names: missing.map((f) => f.label).join(", ") })}</p>}
        </div>
      </Card>
      <FormBuilder
        key={round}
        form={form}
        onChange={change}
        translateScope={scope}
        layout={{
          fields: palette,
          preview: () => <Preview form={form} object={object} />,
          settings: (field, patch) => {
            const f = field as DesignField;
            const base = object.fields.find((x) => x.key === f.key)?.label ?? f.key;
            return (
              <div className="space-y-4">
                <InputField
                  label={t("form.field.label")}
                  placeholder={base}
                  value={f.own_label ?? ""}
                  translateRef={scope && f.own_label ? `${scope}:f:${f.key}:label` : undefined}
                  onChange={(v) => patch({ own_label: v.slice(0, 120), label: v.slice(0, 120) || base } as Partial<DesignField>)}
                />
                <InputField label={t("pages.design.help")} value={f.help} translateRef={scope && f.help ? `${scope}:f:${f.key}:help` : undefined} onChange={(v) => patch({ help: v.slice(0, 500) })} />
              </div>
            );
          },
        }}
      />
      <TemplatePicker open={picking} onOpenChange={setPicking} onPick={(x) => void takeTemplate(x.id)} />
    </>
  );
}

export function FormDesigner({ pageId, c, onChange }: { pageId?: string; c: Component; onChange: Patch }) {
  const t = useT();
  const [object, setObject] = useState<DesignObject | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let stop = false;
    api<DesignObject>(`/objects/${c.object_id}?live=true`).then(
      (o) => !stop && setObject(o),
      (e: unknown) => !stop && setError(humanMessage(e)),
    );
    return () => void (stop = true);
  }, [c.object_id]);
  if (error) return <Alert>{error}</Alert>;
  if (!object) return <ProgressIndicator active step={t("pages.loading")} />;
  return <Designer pageId={pageId} c={c} object={object} onChange={onChange} />;
}
