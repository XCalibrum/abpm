// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { ChoiceList, conditionsOf, emptyFilter, FilterBuilder, PickerChoiceField, Switch, toFilterTree } from "@/modules/design_system";
import type { FormField } from "@/modules/forms";
import type { ObjectField as RecordField } from "@/modules/objects/ObjectsPage";
import type { ObjectSection } from "@/modules/objects/layout";
import { RecordFields } from "@/modules/objects/RecordFields";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { OBJECT_SOURCE } from "./ObjectStepFields";
import { describeSource } from "./sourceExpr";
import { SourceButton } from "./SourcePicker";
import type { ProcessSpec } from "./processApi";

const BY_FILTER = "__filter";

interface Definition {
  name: string;
  fields: RecordField[];
  sections?: ObjectSection[] | null;
}

function useDefinition(objectId: string): Definition | null {
  const [found, setFound] = useState<{ id: string; definition: Definition } | null>(null);
  useEffect(() => {
    if (!objectId) return;
    let live = true;
    api<Definition>(`/objects/${objectId}`).then(
      (definition) => live && setFound({ id: objectId, definition: { ...definition, fields: definition.fields ?? [] } }),
      () => live && setFound(null),
    );
    return () => void (live = false);
  }, [objectId]);
  return found?.id === objectId ? found.definition : null;
}

/**
 * Ustawienia elementu „Obiekt” w formularzu zadania manualnego: typ obiektu, jak pobrać rekordy dla instancji
 * (warunki z wartościami z procesu albo krok „Odczytaj z obiektu”) i co człowiek może z nimi zrobić.
 */
export function ObjectElementSettings({ spec, field, onChange }: { spec: ProcessSpec; field: FormField; onChange: (patch: Partial<FormField>) => void }) {
  const t = useT();
  const objectId = field.object_id ?? "";
  const definition = useDefinition(objectId);
  const reads = spec.steps.filter((s) => s.kind === "object_read" && s.object_id === objectId);
  const editable = field.editable !== false;
  // etykieta idzie za nazwą obiektu, dopóki nikt jej nie wpisał
  const [chosen, setChosen] = useState(false);
  useEffect(() => {
    if (!chosen || !definition) return;
    setChosen(false);
    onChange({ label: definition.name });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- tylko po wyborze obiektu
  }, [chosen, definition]);
  const automatic = !field.label.trim() || field.label === t("form.type.object");
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">{t("proc.object.type")}</p>
      <PickerChoiceField
        label={t("proc.object.type")}
        source={OBJECT_SOURCE}
        value={objectId || null}
        currentLabel={definition?.name}
        onChange={(object_id) => {
          const read = spec.steps.find((s) => s.kind === "object_read" && s.object_id === object_id);
          setChosen(automatic);
          onChange({ object_id, records_from: read?.id ?? "", filters: emptyFilter() });
        }}
        empty={<p className="text-sm text-muted">{t("obj.step.none")}</p>}
      />
      {objectId && (
        <>
          {reads.length > 0 && (
            <ChoiceList
              label={t("proc.object.records")}
              value={field.records_from || BY_FILTER}
              onChange={(v) => onChange({ records_from: v === BY_FILTER ? "" : v })}
              choices={[{ value: BY_FILTER, label: t("proc.object.by_filter") }, ...reads.map((s) => ({ value: s.id, label: t("proc.object.from_step", { name: s.title }) }))]}
            />
          )}
          {!field.records_from && (
            <FilterBuilder
              label={t("proc.object.selection")}
              fields={(definition?.fields ?? []).map((f) => ({ key: f.key, label: f.label }))}
              value={toFilterTree(field.filters)}
              onChange={(filters) => onChange({ filters })}
              recentKey={`element.${objectId}`}
              valueText={(v) => describeSource(String(v ?? ""), spec, t)}
              renderValue={(c, setValue, name) => <SourceButton label={name} value={String(c.value ?? "")} onChange={setValue} />}
            />
          )}
          {!field.records_from && conditionsOf(toFilterTree(field.filters)).length === 0 && <p className="text-xs text-warning">{t("proc.object.need_condition")}</p>}
          <div className="space-y-2">
            <Switch checked={editable} onChange={(on) => onChange({ editable: on })} label={t("proc.object.editable")} />
            {editable && (
              <div className="pl-11">
                <Switch checked={field.save !== false} onChange={(save) => onChange({ save })} label={t("proc.object.save")} />
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

/** Podgląd elementu w kreatorze: pola obiektu w jego układzie (sekcje i kolumny), bez danych. */
export function ObjectElementPreview({ field }: { field: FormField }) {
  const t = useT();
  const definition = useDefinition(field.object_id ?? "");
  return (
    <section aria-label={field.label} className="space-y-3 rounded-lg border border-border p-3">
      <h3 className="text-sm font-semibold">{field.label}</h3>
      {!field.object_id && <p className="text-sm text-muted">{t("proc.object.none")}</p>}
      {definition && <RecordFields fields={definition.fields} sections={definition.sections} values={{}} onChange={() => undefined} readOnly={field.editable === false} label={definition.name} />}
    </section>
  );
}
