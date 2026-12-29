// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";
import { Card, ImageView, InputField, Segmented, Switch, TextArea } from "@/modules/design_system";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { useLocalizedForm } from "./formTranslations";
import { useObjectForm } from "./objectFormModel";
import { PrincipalInput } from "./PrincipalInput";
import { RecordChoice } from "./RecordPicker";
import { FileFieldInput, type FileRef } from "./FileField";
import { ResultValue } from "./ResultValue";
import { TableView } from "./TableView";
import { allFields, isInput, optionLabel, resolveOptions, RESULT_TYPES, type TableValue, GRID_CLASS, alignClass, selfAlignClass, type Form, type FormField, type Values } from "./formModel";

/**
 * Tabela z wierszami z kroku procesu (`TableView`): wiersze są zaznaczane jako radio albo pola wyboru, a w trybie tylko do
 * odczytu pokazane bez zaznaczania. Nagłówek kolumn tylko na szerokich ekranach, bez poziomego przewijania.
 */
function TableInput({ field, value, onChange, error, readOnly }: { field: FormField; value: unknown; onChange: (v: unknown) => void; error?: string; readOnly: boolean }) {
  const table = (value && typeof value === "object" && "rows" in value ? value : { rows: [], selected: [] }) as TableValue;
  const columns = field.columns?.length ? field.columns : Object.keys(table.rows[0] ?? {}).map((key) => ({ key, label: key }));
  const mode = readOnly ? "none" : (field.select ?? "one");
  const toggle = (i: number) => {
    const has = table.selected.includes(i);
    const selected = mode === "many" ? (has ? table.selected.filter((x) => x !== i) : [...table.selected, i].sort((a, b) => a - b)) : [i];
    onChange({ ...table, selected });
  };
  return (
    <fieldset aria-invalid={error ? true : undefined}>
      <legend className="mb-1 text-sm text-muted">
        {field.label}
        {field.required && mode !== "none" && <span aria-hidden> *</span>}
      </legend>
      {table.rows.length === 0 ? <p className="text-sm text-muted">—</p> : <TableView columns={columns} rows={table.rows} selected={table.selected} mode={mode} look={field} label={field.label} onToggle={toggle} />}
      {field.help && <p className="text-xs text-muted">{field.help}</p>}
      {error && <p className="mt-1 text-xs text-danger">{error}</p>}
    </fieldset>
  );
}

/** Parametr „Rekord obiektu”: istniejący rekord (id) albo pola nowego rekordu (obiekt), które serwer zapisze przy starcie. */
function RecordInput({ field, value, onChange, error }: { field: FormField; value: unknown; onChange: (v: unknown) => void; error?: string }) {
  const t = useT();
  const isNew = !!value && typeof value === "object";
  const objectId = field.object_id ?? "";
  const { form, error: loadError } = useObjectForm(isNew ? objectId : "");
  return (
    <fieldset aria-invalid={error ? true : undefined} className="space-y-2">
      <legend className="mb-1 text-sm text-muted">
        {field.label}
        {field.required && <span aria-hidden> *</span>}
      </legend>
      {!field.existing_only && (
        <Segmented<"existing" | "new">
          label={`${t("record.mode")}: ${field.label}`}
          value={isNew ? "new" : "existing"}
          onChange={(m) => onChange(m === "new" ? {} : "")}
          options={[
            { value: "existing", label: t("record.existing") },
            { value: "new", label: t("record.new") },
          ]}
        />
      )}
      {!isNew && <RecordChoice objectId={objectId} value={String(value ?? "")} onChange={onChange} label={field.label} />}
      {loadError && <p className="text-xs text-danger">{loadError}</p>}
      {isNew && form && (
        <div className="rounded-lg border border-border p-3">
          <FormFill form={form} values={value as Values} onChange={onChange} label={field.label} />
        </div>
      )}
      {field.help && <p className="text-xs text-muted">{field.help}</p>}
      {error && <p className="mt-1 text-xs text-danger">{error}</p>}
    </fieldset>
  );
}

/** Jedno pole do wypełnienia: wartości trzymane jako teksty (liczby i daty waliduje serwer). */
function FieldInput({ field, value, onChange, error, tools }: { field: FormField; value: unknown; onChange: (v: unknown) => void; error?: string; tools?: ReactNode }) {
  const label = field.label;
  const help = field.help ? <p className="text-xs text-muted">{field.help}</p> : null;
  switch (field.type) {
    case "file":
      return (
        <div>
          <FileFieldInput label={label} required={field.required} value={value && typeof value === "object" ? (value as FileRef) : null} error={error} onChange={(v) => onChange(v ?? "")} />
          {help}
        </div>
      );
    case "record":
      return <RecordInput field={field} value={value} onChange={onChange} error={error} />;
    case "user":
    case "group":
      return <PrincipalInput field={field} value={value} onChange={onChange} error={error} />;
    case "table":
      return <TableInput field={field} value={value} onChange={onChange} error={error} readOnly={false} />;
    case "textarea":
      return (
        <div>
          <TextArea label={field.required ? `${label} *` : label} value={String(value ?? "")} onChange={onChange} rows={4} error={error} tools={tools} />
          {help}
        </div>
      );
    case "boolean":
      return (
        <div>
          <Switch checked={value === true} onChange={onChange} label={label} />
          {help}
          {error && <p className="text-xs text-danger">{error}</p>}
        </div>
      );
    case "choice":
    case "multi": {
      const multi = field.type === "multi";
      const picked = multi ? (Array.isArray(value) ? (value as string[]) : []) : [String(value ?? "")];
      const options = resolveOptions(field.options);
      const toggle = (o: string) => onChange(multi ? (picked.includes(o) ? picked.filter((x) => x !== o) : [...picked, o]) : o);
      return (
        <fieldset aria-invalid={error ? true : undefined}>
          <legend className="mb-1 text-sm text-muted">
            {label}
            {field.required && <span aria-hidden> *</span>}
          </legend>
          <div role={multi ? "group" : "radiogroup"} aria-label={label} className="flex flex-wrap gap-1.5">
            {options.map((o) => (
              <button
                key={o.key}
                type="button"
                role={multi ? "checkbox" : "radio"}
                aria-checked={picked.includes(o.key)}
                onClick={() => toggle(o.key)}
                className={cn("rounded-full border px-3 py-1 text-sm", picked.includes(o.key) ? "border-accent bg-accent/10 text-accent" : "border-field text-muted hover:border-accent hover:text-text")}
              >
                {o.label}
              </button>
            ))}
          </div>
          {help}
          {error && <p className="mt-1 text-xs text-danger">{error}</p>}
        </fieldset>
      );
    }
    default:
      return (
        <div>
          <InputField
            label={field.unit ? `${label} (${field.unit})` : label}
            value={String(value ?? "")}
            onChange={onChange}
            type={field.type === "number" ? "number" : field.type === "date" ? DATE_INPUT[field.date_format ?? "date"] : "text"}
            required={field.required}
            error={error}
            {...(field.type === "number" ? { min: field.min ?? undefined, max: field.max ?? undefined, step: field.step_by ?? "any" } : {})}
            {...(field.type === "date" ? { min: field.min_date || undefined, max: field.max_date || undefined } : {})}
            {...(field.type === "text" && field.max_length ? { maxLength: field.max_length } : {})}
          />
          {help}
        </div>
      );
  }
}

const DATE_INPUT = { date: "date", datetime: "datetime-local", time: "time" } as const;

/** Własna kontrolka pola (np. wybór rekordu w oknie) w miejscu, które pole zajmuje w układzie. */
export type CustomInput = (p: { field: FormField; value: unknown; onChange: (v: unknown) => void; error?: string }) => ReactNode;

const shown = (value: unknown, field?: FormField): string => {
  if (value === undefined || value === null || value === "" || (Array.isArray(value) && value.length === 0)) return "—";
  if (typeof value === "boolean") return value ? "tak" : "nie";
  if (field && (field.type === "choice" || field.type === "multi")) return Array.isArray(value) ? value.map((v) => optionLabel(field, v)).join(", ") : optionLabel(field, value);
  return Array.isArray(value) ? value.join(", ") : String(value);
};
const isLink = (v: string) => /^https?:\/\//.test(v);

/** Pole tylko do odczytu: etykieta i wartość jako tekst (brak danych = „—”, nigdy 0 ani zmyślony tekst). */
function ReadOnlyField({ field, value, needsDecision, decisionLabel }: { field: FormField; value: unknown; needsDecision: boolean; decisionLabel: string }) {
  if (RESULT_TYPES.includes(field.type)) {
    return (
      <div>
        <p className="text-xs text-muted">{field.label}</p>
        <div className="break-words text-sm">
          <ResultValue field={field} value={value} />
        </div>
      </div>
    );
  }
  const text = shown(value, field);
  return (
    <div>
      <p className="text-xs text-muted">{field.label}</p>
      <div className={cn("whitespace-pre-wrap break-words text-sm", text === "—" && "text-muted")}>
        {isLink(text) ? (
          <a href={text} target="_blank" rel="noreferrer" className="text-accent underline">
            {text}
          </a>
        ) : field.type === "textarea" && text !== "—" ? (
          <Markdown text={text} />
        ) : (
          text
        )}
      </div>
      {needsDecision && <p className="text-xs text-warning">{decisionLabel}</p>}
    </div>
  );
}

function Wrap({ title, scope, tools, children }: { title: string; scope?: string; tools?: ReactNode; children: ReactNode }) {
  if (scope && title) return <Card title={title} collapseKey={`${scope}.${title}`}>{children}</Card>;
  return (
    <section className="space-y-3">
      {title && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">{title}</h3>
          {tools}
        </div>
      )}
      {children}
    </section>
  );
}

/**
 * Formularz do wypełnienia przez człowieka (zadanie manualne, podgląd w kreatorze). `readOnly` — wszystkie pola jako
 * tekst; `lockedKeys` — tylko te pola; `undecided` — pola bez pewnej wartości („wymaga decyzji”).
 */
export function FormFill({ form: original, translateScope, values, onChange, errors = {}, label, readOnly = false, lockedKeys, undecided = [], decisionLabel = "", renderObject, collapseScope, tools, custom }: { form: Form; /** właściciel formularza: etykiety w języku użytkownika, gdy są przetłumaczone */ translateScope?: string; values: Values; onChange: (v: Values) => void; errors?: Record<string, string>; label: string; readOnly?: boolean; lockedKeys?: ReadonlySet<string>; undecided?: string[]; decisionLabel?: string; /** widok elementu „Obiekt” (rekordy obiektu) */ renderObject?: (field: FormField) => ReactNode; /** sekcje z tytułem jako zwijane karty, stan pamiętany pod tym kluczem */ collapseScope?: string; /** przyciski formularza: w pierwszym wierszu (tytuł sekcji albo pole tekstowe), bez osobnej linijki */ tools?: ReactNode; /** własne kontrolki pól według klucza */ custom?: Record<string, CustomInput> }) {
  const form = useLocalizedForm(original, translateScope);
  if (allFields(form).length === 0) return null;
  const top = form.sections.findIndex((s) => s.fields.length > 0);
  const head = form.sections[top];
  const first = head?.fields[0];
  const inTitle = !!head?.title && !collapseScope;
  const inField = !inTitle && !head?.title && first?.type === "textarea" && !readOnly && !lockedKeys?.has(first.key);
  return (
    <div role="group" aria-label={label} className="space-y-5">
      {tools && !inTitle && !inField && <div className="flex justify-end">{tools}</div>}
      {form.sections.map((sec, i) =>
        sec.fields.length === 0 ? null : (
          <Wrap key={i} title={sec.title} scope={collapseScope} tools={inTitle && i === top ? tools : undefined}>
            <div className={cn("grid gap-3", GRID_CLASS[sec.columns ?? 2], alignClass(sec))}>
              {sec.fields.map((f) => {
                if (f.type === "object") return <div key={f.key} className="col-span-full">{renderObject?.(f)}</div>;
                if (!isInput(f)) {
                  if (f.type === "image") {
                    return (
                      <div key={f.key} className={cn((sec.columns ?? 2) > 1 && "sm:col-span-2", selfAlignClass(sec))}>
                        <ImageView imageId={f.image_id ?? ""} crop={f.crop} width={f.width ?? 0} alt={f.label} />
                      </div>
                    );
                  }
                  return f.type === "spacer" ? (
                    <div key={f.key} aria-hidden className="hidden min-h-14 sm:block" />
                  ) : (
                    <div key={f.key} className={cn("text-sm", (sec.columns ?? 2) > 1 && "sm:col-span-2", selfAlignClass(sec))}>
                      {f.label && <p className="font-medium">{f.label}</p>}
                      <Markdown text={f.ai ? String(values[f.key] ?? "") : (f.value ?? "")} />
                    </div>
                  );
                }
                const needs = undecided.includes(f.key);
                const locked = (readOnly || lockedKeys?.has(f.key) || RESULT_TYPES.includes(f.type)) && !needs;
                return (
                  <div key={f.key} className={cn(f.type === "boolean" && selfAlignClass(sec), (sec.columns ?? 2) > 1 && (f.type === "textarea" || f.type === "multi" || f.type === "choice" || f.type === "table" || f.type === "data" || f.type === "json" || f.type === "record") ? "sm:col-span-2" : undefined)}>
                    {locked && f.type === "table" ? (
                      <TableInput field={f} value={values[f.key]} onChange={() => {}} readOnly />
                    ) : locked ? (
                      <ReadOnlyField field={f} value={values[f.key]} needsDecision={false} decisionLabel={decisionLabel} />
                    ) : custom?.[f.key] ? (
                      custom[f.key]!({ field: f, value: values[f.key], onChange: (v) => onChange({ ...values, [f.key]: v }), error: errors[f.key] })
                    ) : (
                      <>
                        <FieldInput field={f} value={values[f.key]} onChange={(v) => onChange({ ...values, [f.key]: v })} error={errors[f.key]} tools={inField && f === first ? tools : undefined} />
                        {needs && <p className="text-xs text-warning">{decisionLabel}</p>}
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          </Wrap>
        ),
      )}
    </div>
  );
}
