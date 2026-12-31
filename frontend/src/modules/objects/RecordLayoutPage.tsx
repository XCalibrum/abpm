// SPDX-License-Identifier: LicenseRef-ABPM
/** Układ rekordu (`/config/objects/:objectId/layouts/_new|:key`): nazwa, warunek i kreator z polami obiektu. */
import { PresenceMark, SyncNotice, useTouched, useVersioned } from "@/modules/presence";
import { useCallback, useEffect, useMemo, useState, useRef } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { emptyFilter, FilterBuilder, FormPage, InputField, pruneFilter, Switch, type FilterGroup } from "@/modules/design_system";
import { FormBuilder, type Form, type FormField, type Values } from "@/modules/forms";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { fromForm, toForm } from "./builder";
import { useFilterValues } from "./filterValues";
import { withLayout, type LayoutSection, type RecordLayout } from "./layout";
import { conditionFields, saveLayouts, useLayoutOwner, type LayoutOwner } from "./layouts";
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
  const { object, setObject, error: loadError } = useLayoutOwner(objectId);
  const [name, setName] = useState("");
  const [isDefault, setDefault] = useState(false);
  const [when, setWhen] = useState<FilterGroup>(emptyFilter);
  const [form, setForm] = useState<Form | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const creating = layoutKey === NEW;
  /** lista układów z ostatniego zapisu (na ekranie zostaje ta z wczytania) */
  const written = useRef<RecordLayout[] | null>(null);
  const fields = object?.fields ?? NONE;
  const palette = useMemo(() => toForm(fields, null).sections.flatMap((s) => s.fields), [fields]);
  const filterFields = useMemo(() => conditionFields(fields).map((f) => ({ key: f.key, label: f.label, type: f.type })), [fields]);
  const { renderValue, valueText } = useFilterValues(fields);
  const back = `/config/objects/${objectId}`;
  const touched = useTouched();
  const adopt = useCallback(
    (fresh: LayoutOwner) => {
      touched.reset();
      setErrors([]);
      written.current = null;
      setObject(fresh);
    },
    [setObject, touched],
  );
  const sync = useVersioned<LayoutOwner>({
    kind: "object",
    id: objectId,
    load: () => api<LayoutOwner>(`/objects/${objectId}`),
    revision: (o) => o.layouts_revision,
    adopt,
    dirty: touched.dirty,
    onError: (message) => setErrors([message]),
  });
  const { seen } = sync;

  useEffect(() => {
    if (!object) return;
    seen(object);
    const list = object.layouts ?? [];
    const found = list.find((l) => l.key === layoutKey);
    if (!creating && !found) return setErrors([t("obj.layout.missing")]);
    let n = list.length + 1;
    while (list.some((l) => l.name === t("obj.layout.new_name", { n }))) n += 1;
    setName(found?.name ?? t("obj.layout.new_name", { n }));
    setDefault(found?.default ?? false);
    setWhen(found?.when ?? emptyFilter());
    setForm(toBuilder(found?.sections ?? [{ title: "", columns: 2, fields: [] }], toForm(object.fields, null).sections.flatMap((s) => s.fields)));
  }, [object, layoutKey, creating, t, seen]);

  const current = (): RecordLayout => ({
    key: creating ? "" : layoutKey,
    name: name.trim(),
    default: isDefault,
    when: pruneFilter(when),
    sections: toSections(form!, (n) => t("obj.section.default", { n })),
  });
  const submit = async (list: RecordLayout[] = written.current ?? object?.layouts ?? []) => {
    if (!form) return false;
    const titles = form.sections.map((s) => s.title.trim()).filter(Boolean);
    if (new Set(titles).size !== titles.length) {
      setErrors([t("obj.section.duplicate")]);
      return false;
    }
    const mine = current();
    // domyślny jest najwyżej jeden, więc nowy domyślny zdejmuje flagę z poprzedniego
    const others = mine.default ? list.map((l) => ({ ...l, default: false })) : list;
    setBusy(true);
    setErrors([]);
    try {
      const found = !creating && others.some((l) => l.key === layoutKey);
      const next = found ? others.map((l) => (l.key === layoutKey ? mine : l)) : [...others, mine];
      if (!(await sync.write((query) => saveLayouts(objectId, next, query)))) return false;
      written.current = next;
      touched.reset();
      if (creating) navigate(back, { replace: true });
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const overwrite = async () => {
    const fresh = await sync.rebase();
    if (fresh) await submit(fresh.layouts ?? []);
  };

  return (
    <div {...touched.props}>
    <FormPage
      title={creating ? t("obj.layout.new") : name || "…"}
      crumbs={[{ label: t("nav.objects"), to: "/config/objects" }, { label: object?.name ?? "…", to: back }]}
      cancelTo={back}
      onSubmit={() => submit()}
      autoSave={creating ? undefined : form ? [name, isDefault, when, form] : null}
      submitLabel={creating ? t("agent.create") : undefined}
      busy={busy}
      errors={loadError ? [loadError, ...errors] : errors}
      extraActions={<PresenceMark kind="object" id={objectId} />}
      below={form && <FormBuilder key={sync.epoch} form={form} onChange={setForm} layout={{ fields: palette, preview: () => <Preview objectId={objectId} fields={fields} layout={current()} /> }} />}
    >
      <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
      <InputField label={t("obj.layout.name")} value={name} onChange={(v) => setName(v.slice(0, 80))} required />
      <Switch checked={isDefault} onChange={setDefault} label={t("obj.layout.default_switch")} />
      <FilterBuilder label={t("obj.layout.when")} empty={t("obj.layout.when_none")} fields={filterFields} value={when} onChange={setWhen} renderValue={renderValue} valueText={valueText} recentKey={objectId} />
    </FormPage>
    </div>
  );
}
