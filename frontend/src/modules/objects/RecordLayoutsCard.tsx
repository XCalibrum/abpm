// SPDX-License-Identifier: LicenseRef-ABPM
import { LayoutTemplate, Plus, Trash2, X } from "lucide-react";
import { Button, Card, InputField, Segmented, Switch } from "@/modules/design_system";
import { FieldsField, type FieldInfo } from "@/modules/pages/FieldsField";
import { useT } from "@/shared/i18n";
import type { LayoutSection, RecordLayout } from "./layout";

const COLUMNS = ["1", "2", "3", "4"] as const;

/**
 * Nazwane układy widoku rekordu: każdy wybiera pola i ich kolejność w sekcjach, jeden może być domyślny (zastępuje
 * wtedy układ z pól w Danych obiektu i na stronach). Zapisują się razem z obiektem, bez publikacji.
 */
export function RecordLayoutsCard({ layouts, fields, onChange }: { layouts: RecordLayout[]; fields: FieldInfo[]; onChange: (layouts: RecordLayout[]) => void }) {
  const t = useT();
  const set = (i: number, patch: Partial<RecordLayout>) => onChange(layouts.map((l, n) => (n === i ? { ...l, ...patch } : patch.default ? { ...l, default: false } : l)));
  const setSection = (i: number, k: number, patch: Partial<LayoutSection>) => set(i, { sections: layouts[i]!.sections.map((s, n) => (n === k ? { ...s, ...patch } : s)) });
  const add = () => {
    let n = layouts.length + 1;
    while (layouts.some((l) => l.name === t("obj.layout.new_name", { n }))) n += 1;
    onChange([...layouts, { key: "", name: t("obj.layout.new_name", { n }), default: false, sections: [{ title: "", columns: 2, fields: [] }] }]);
  };
  return (
    <Card
      title={t("obj.layouts")}
      icon={LayoutTemplate}
      info={t("obj.layouts.hint")}
      collapseKey="object.layouts"
      actions={
        <Button variant="ghost" onClick={add}>
          <Plus size={14} aria-hidden />
          {t("obj.layout.add")}
        </Button>
      }
    >
      {layouts.length === 0 ? (
        <p className="text-sm text-muted">{t("obj.layouts.empty")}</p>
      ) : (
        <ul className="space-y-3">
          {layouts.map((l, i) => (
            <li key={i} className="space-y-3 rounded-lg border border-border p-3">
              <div className="flex flex-wrap items-end gap-3">
                <InputField className="min-w-48 flex-1" label={t("obj.layout.name")} value={l.name} onChange={(name) => set(i, { name: name.slice(0, 80) })} required />
                <Switch checked={l.default} onChange={(on) => set(i, { default: on })} label={t("obj.layout.default_for", { name: l.name })} />
                <Button variant="ghost" aria-label={t("obj.layout.remove", { name: l.name })} onClick={() => onChange(layouts.filter((_, n) => n !== i))}>
                  <Trash2 size={14} aria-hidden />
                </Button>
              </div>
              <ol aria-label={t("obj.layout.sections", { name: l.name })} className="space-y-2">
                {l.sections.map((s, k) => (
                  <li key={k} className="space-y-2 rounded-md border border-dashed border-border p-2">
                    <div className="flex flex-wrap items-end gap-3">
                      <InputField className="min-w-40 flex-1" label={t("obj.layout.section_title", { n: k + 1 })} value={s.title} onChange={(title) => setSection(i, k, { title: title.slice(0, 80) })} />
                      <Segmented label={t("obj.layout.section_columns", { n: k + 1 })} value={String(s.columns)} onChange={(v) => setSection(i, k, { columns: Number(v) })} options={COLUMNS.map((c) => ({ value: c, label: c }))} />
                      {l.sections.length > 1 && (
                        <Button variant="ghost" aria-label={t("obj.layout.section_remove", { n: k + 1 })} onClick={() => set(i, { sections: l.sections.filter((_, n) => n !== k) })}>
                          <X size={14} aria-hidden />
                        </Button>
                      )}
                    </div>
                    <FieldsField label={t("obj.layout.section_fields", { n: k + 1 })} empty={t("obj.layout.section_empty")} fields={fields} value={s.fields} onChange={(keys) => set(i, { sections: l.sections.map((x, n) => (n === k ? { ...x, fields: keys } : { ...x, fields: x.fields.filter((f) => !keys.includes(f)) })) })} />
                  </li>
                ))}
              </ol>
              <Button variant="ghost" onClick={() => set(i, { sections: [...l.sections, { title: "", columns: 2, fields: [] }] })}>
                <Plus size={14} aria-hidden />
                {t("obj.layout.section_add")}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
