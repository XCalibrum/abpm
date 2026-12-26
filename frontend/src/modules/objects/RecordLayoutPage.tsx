// SPDX-License-Identifier: LicenseRef-ABPM
/** Układ rekordu (`/config/objects/:objectId/layouts/_new|:key`): nazwa, warunek i kreator z polami obiektu. */
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { emptyFilter, FilterBuilder, FormPage, InputField, pruneFilter, Switch, type FilterGroup } from "@/modules/design_system";
import { FormBuilder, type Form, type FormField, type Values } from "@/modules/forms";
import { humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { fromForm, toForm } from "./builder";
import { useFilterValues } from "./filterValues";
import { withLayout, type LayoutSection, type RecordLayout } from "./layout";
import { conditionFields, saveLayouts, useLayoutOwner } from "./layouts";
import type { ObjectField } from "./ObjectsPage";
import { RecordFields } from "./RecordFields";

const NEW = "_new";
const NONE: ObjectField[] = [];

/** Układ jako formularz kreatora: w sekcjach grafiki i pola obiektu w kolejności układu. */
function toBuilder(sections: LayoutSection[], fields: FormField[]): Form {
  const byKey = new Map(fields.map((f) => [f.key, f]));
  return {
    sections: sections.map((s, si) => ({
      title: s.title,
      columns: s.columns as 1 | 2 | 3 | 4,
      halign: s.halign,
      valign: s.valign,
      fields: [
        ...(s.images ?? []).map((img, n): FormField => ({ key: `grafika_${si}_${n}`, label: img.alt ?? "", type: "image", required: false, help: "", options: [], image_id: img.image_id, crop: img.crop ?? null, width: img.width ?? 0 })),
        ...s.fields.map((k) => byKey.get(k)).filter((f): f is FormField => !!f),
      ],
    })),
  };
}

/** Sekcje do zapisu. Nazwy i grafiki liczy ten sam przekład co w edytorze obiektu. */
function toSections(form: Form, defaultTitle: (n: number) => string): LayoutSection[] {
  const laid = fromForm(form, defaultTitle).sections;
  return form.sections.map((s, i) => ({
    title: laid[i]?.title ?? s.title.trim(),
    columns: s.columns ?? 1,
    halign: s.halign ?? "left",
    valign: s.valign ?? "top",
    images: laid[i]?.images ?? [],
    fields: s.fields.filter((f) => f.type !== "image").map((f) => f.key),
  }));
}

function Preview({ objectId, fields, layout }: { objectId: string; fields: ObjectField[]; layout: RecordLayout }) {
  const t = useT();
  const [values, setValues] = useState<Values>({});
  const laid = withLayout(fields, null, layout, false);
  return <RecordFields objectId={objectId} fields={laid.fields} sections={laid.sections} values={values} onChange={setValues} label={t("form.fill")} />;
}

export function RecordLayoutPage() {
  const { objectId = "", layoutKey = NEW } = useParams();
  return <LayoutEditor key={`${objectId}/${layoutKey}`} objectId={objectId} layoutKey={layoutKey} />;
}

function LayoutEditor({ objectId, layoutKey }: { objectId: string; layoutKey: string }) {
  const t = useT();
  const navigate = useNavigate();
  const { object, error: loadError } = useLayoutOwner(objectId);
  const [name, setName] = useState("");
  const [isDefault, setDefault] = useState(false);
  const [when, setWhen] = useState<FilterGroup>(emptyFilter);
  const [form, setForm] = useState<Form | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const creating = layoutKey === NEW;
  const fields = object?.fields ?? NONE;
  const palette = useMemo(() => toForm(fields, null).sections.flatMap((s) => s.fields), [fields]);
  const filterFields = useMemo(() => conditionFields(fields).map((f) => ({ key: f.key, label: f.label, type: f.type })), [fields]);
  const { renderValue, valueText } = useFilterValues(fields);
  const back = `/config/objects/${objectId}`;

  useEffect(() => {
    if (!object) return;
    const list = object.layouts ?? [];
    const found = list.find((l) => l.key === layoutKey);
    if (!creating && !found) return setErrors([t("obj.layout.missing")]);
    let n = list.length + 1;
    while (list.some((l) => l.name === t("obj.layout.new_name", { n }))) n += 1;
    setName(found?.name ?? t("obj.layout.new_name", { n }));
    setDefault(found?.default ?? false);
    setWhen(found?.when ?? emptyFilter());
    setForm(toBuilder(found?.sections ?? [{ title: "", columns: 2, fields: [] }], toForm(object.fields, null).sections.flatMap((s) => s.fields)));
  }, [object, layoutKey, creating, t]);

  const current = (): RecordLayout => ({
    key: creating ? "" : layoutKey,
    name: name.trim(),
    default: isDefault,
    when: pruneFilter(when),
    sections: toSections(form!, (n) => t("obj.section.default", { n })),
  });
  const submit = async () => {
    if (!form) return;
    const titles = form.sections.map((s) => s.title.trim()).filter(Boolean);
    if (new Set(titles).size !== titles.length) return setErrors([t("obj.section.duplicate")]);
    const mine = current();
    const list = object?.layouts ?? [];
    // domyślny jest najwyżej jeden, więc nowy domyślny zdejmuje flagę z poprzedniego
    const others = mine.default ? list.map((l) => ({ ...l, default: false })) : list;
    setBusy(true);
    setErrors([]);
    try {
      await saveLayouts(objectId, creating ? [...others, mine] : others.map((l) => (l.key === layoutKey ? mine : l)));
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage
      title={creating ? t("obj.layout.new") : name || "…"}
      crumbs={[{ label: t("nav.objects"), to: "/config/objects" }, { label: object?.name ?? "…", to: back }]}
      cancelTo={back}
      onSubmit={submit}
      busy={busy}
      errors={loadError ? [loadError, ...errors] : errors}
      below={form && <FormBuilder form={form} onChange={setForm} layout={{ fields: palette, preview: () => <Preview objectId={objectId} fields={fields} layout={current()} /> }} />}
    >
      <InputField label={t("obj.layout.name")} value={name} onChange={(v) => setName(v.slice(0, 80))} required />
      <Switch checked={isDefault} onChange={setDefault} label={t("obj.layout.default_switch")} />
      <FilterBuilder label={t("obj.layout.when")} empty={t("obj.layout.when_none")} fields={filterFields} value={when} onChange={setWhen} renderValue={renderValue} valueText={valueText} recentKey={objectId} />
    </FormPage>
  );
}
