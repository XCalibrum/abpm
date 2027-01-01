// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useMemo, useState } from "react";
import { FormFill, formOf, type CustomInput, type Form, type FormField, type Values } from "@/modules/forms";
import { api } from "@/shared/api";
import { layoutOf, type ObjectSection } from "./layout";
import { narrowFields, pruneValues } from "./valueRules";
import { FileFieldInput } from "@/modules/forms";
import { asFileRef, type ObjectField, type ObjectOption } from "./ObjectsPage";

/** Definicja obiektu jako formularz: rekord edytuje się tymi samymi kontrolkami co zadania manualne. */
export function formFor(fields: ObjectField[], refOptions: Record<string, ObjectOption[]> = {}, sections?: ObjectSection[] | null): Form {
  const field = (f: ObjectField): FormField =>
    ({
      key: f.key,
      label: f.label,
      // odwołanie wybiera się z rekordów obiektu docelowego jak opcję
      type: f.type === "reference" ? "choice" : f.type,
      required: f.required,
      help: (f as { help?: string }).help ?? "",
      options: f.type === "reference" ? (refOptions[f.key] ?? []) : f.options,
      ...(f.date_format ? { date_format: f.date_format } : {}),
      source: "manual",
      step: "",
      part: "summary",
      ai: false,
      prompt: "",
      value: "",
    }) as FormField;
  // pliki mają własną kontrolkę (FileFieldInput), formularz zadań takiego typu nie zna
  const inForm = fields.filter((f) => f.type !== "file");
  // układ z definicji obiektu (sekcje i kolumny), puste sekcje w formularzu pomijane
  const laid = layoutOf(inForm, sections).filter((s) => s.fields.length > 0 || (s.images?.length ?? 0) > 0);
  return formOf({ sections: laid.map((s, si) => ({ title: s.title, columns: s.columns, halign: s.halign, valign: s.valign, fields: [...(s.images ?? []).map((img, n): FormField => ({ key: `grafika_${si}_${n}`, label: img.alt ?? "", type: "image", required: false, help: "", options: [], image_id: img.image_id, crop: img.crop ?? null, width: img.width ?? 0 })), ...s.fields.map(field)] })) });
}

interface RefTarget {
  fields: ObjectField[];
}
interface RefRecord {
  id: string;
  data: Record<string, unknown>;
}

/** Odwołania: rekordy obiektu docelowego jako lista do wyboru (nazwa rekordu = pierwsze pole tekstowe). */
export function useRefOptions(fields: ObjectField[], enabled = true): Record<string, ObjectOption[]> {
  const [refOptions, setRefOptions] = useState<Record<string, ObjectOption[]>>({});
  const key = (enabled ? fields : [])
    .filter((f) => f.type === "reference" && f.ref_object)
    .map((f) => `${f.key}:${f.ref_object}`)
    .join(",");
  useEffect(() => {
    const refFields = enabled ? fields.filter((f) => f.type === "reference" && f.ref_object) : [];
    if (!refFields.length) return;
    let stop = false;
    void Promise.all(
      refFields.map(async (f) => {
        try {
          const target = await api<RefTarget>(`/objects/${f.ref_object}?live=true`);
          const page = await api<{ items: RefRecord[] }>(`/objects/${f.ref_object}/records?limit=200`);
          const titleKey = (target.fields.find((x) => x.type === "text") ?? target.fields.find((x) => ["textarea", "number", "date", "choice"].includes(x.type)))?.key;
          return [f.key, page.items.map((r) => ({ key: r.id, label: String((titleKey && r.data[titleKey]) || r.id) }))] as const;
        } catch {
          return [f.key, []] as const;
        }
      }),
    ).then((pairs) => !stop && setRefOptions(Object.fromEntries(pairs)));
    return () => void (stop = true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return refOptions;
}

/**
 * Pola rekordu obiektu: te same kontrolki co formularz rekordu w Danych obiektu (z polem Plik i Odwołanie).
 * Używane w formularzu rekordu i w zadaniu manualnym z formularzem obiektu.
 */
export function RecordFields({ objectId, fields, sections, values, onChange, errors = {}, label, readOnly = false, collapseScope, refOptions: given, custom, original }: { /** zapisany obiekt: etykiety pól i sekcji w języku użytkownika */ objectId?: string; fields: ObjectField[]; sections?: ObjectSection[] | null; values: Values; onChange: (v: Values) => void; errors?: Record<string, string>; label: string; readOnly?: boolean; collapseScope?: string; /** gotowe opcje odwołań (np. z serwera strony), bez pobierania rekordów obiektów docelowych */ refOptions?: Record<string, ObjectOption[]>; custom?: Record<string, CustomInput>; /** zapisane wartości rekordu (`{}` dla nowego): wybór pokazuje tylko dozwolone przejścia */ original?: Values }) {
  const fetched = useRefOptions(fields, !given);
  const refOptions = given ?? fetched;
  const narrowed = useMemo(() => narrowFields(fields, values, original), [fields, values, original]);
  const form = useMemo(() => formFor(narrowed, refOptions, sections), [narrowed, refOptions, sections]);
  const change = (next: Values) => onChange(pruneValues(fields, values, next));
  // nowy rekord od razu dostaje domyślny typ, żeby zawężone listy pokazały właściwe wartości
  const kind = fields.find((f) => f.record_type && f.default_type);
  const blank = !readOnly && !!original && Object.keys(original).length === 0 && !!kind && !values[kind.key];
  useEffect(() => {
    if (blank) onChange({ ...values, [kind!.key]: kind!.default_type! });
    // tylko gdy typ jest pusty: `onChange` bywa nową funkcją przy każdym rysowaniu
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [blank]);
  return (
    <>
      <FormFill form={form} translateScope={objectId ? `object:${objectId}` : undefined} values={values} onChange={change} errors={errors} label={label} readOnly={readOnly} collapseScope={collapseScope} custom={custom} />
      {fields
        .filter((f) => f.type === "file")
        .map((f) =>
          readOnly ? (
            <div key={f.key}>
              <p className="text-xs text-muted">{f.label}</p>
              <p className="break-words text-sm">{asFileRef(values[f.key])?.name ?? "—"}</p>
            </div>
          ) : (
          <FileFieldInput key={f.key} label={f.label} required={f.required} value={asFileRef(values[f.key])} error={errors[f.key]} onChange={(file) => onChange({ ...values, [f.key]: file })} />
          ),
        )}
    </>
  );
}
