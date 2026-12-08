// SPDX-License-Identifier: LicenseRef-ABPM
import { Search } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, ChoiceList, InputField, Segmented, Switch, TextArea } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { OPTION_TYPES, SYSTEM_PARTS, resolveOptions, type FormField, type SourcePart } from "./formModel";

/** Wybór źródła pola ze schematu procesu, dostarczany przez edytor procesu (moduł forms go nie zna). */
export interface FieldSourcePicker {
  describe: (field: FormField) => string;
  render: (p: { open: boolean; onClose: () => void; field: FormField; onPick: (patch: Partial<FormField>) => void }) => ReactNode;
}

/** Krok procesu, z którego pole formularza podglądu może brać dane. */
export interface SourceStep {
  id: string;
  title: string;
  /** pola formularza tego kroku (zadanie manualne / podgląd): źródło „pole z zadania” */
  fields?: { key: string; label: string }[];
}

export const AI_PROMPT_MAX = 1000;

type Tab = "manual" | "step" | "input" | "const" | "system" | "ai";

const tabOf = (f: FormField): Tab => (f.ai && f.source !== "const" && f.source !== "system" ? "ai" : (f.source ?? "manual"));

/** Stała wartość pola wyboru: wybiera się ją z opcji (klucze opcji zostają ustalone od razu), nie wpisuje tekstu. */
function ConstOptions({ field, onChange }: { field: FormField; onChange: (patch: Partial<FormField>) => void }) {
  const t = useT();
  const options = resolveOptions(field.options.filter((o) => o.label.trim()));
  // opcje dodaje się w tym samym oknie, nad wyborem źródła
  if (options.length === 0) return null;
  const picked = (field.value ?? "").split(",").filter(Boolean);
  const set = (value: string) => onChange({ value, options: resolveOptions(field.options).filter((o) => o.label.trim()) });
  if (field.type === "choice") return <ChoiceList label={t("form.source.value")} value={picked[0] ?? null} onChange={set} choices={options.map((o) => ({ value: o.key, label: o.label }))} />;
  return (
    <div role="group" aria-label={t("form.source.value")} className="space-y-1.5">
      {options.map((o) => (
        <Switch key={o.key} checked={picked.includes(o.key)} onChange={(on) => set((on ? [...picked, o.key] : picked.filter((k) => k !== o.key)).join(","))} label={o.label} />
      ))}
    </div>
  );
}

/**
 * Wspólny wybór źródła wartości pola, jednakowy dla wszystkich rodzajów pól z wartością: zakładki „Wpisze człowiek”,
 * „Z kroku procesu”, „Stała wartość”, „Informacje o przebiegu”, „AI wybierze” (wskazówka dla AI jako wieloliniowe pole).
 * Krok i jego pole wybiera się w oknie z wyszukiwarką, bo kroków może być tysiąc.
 */
export function FieldSourceEditor({
  field,
  steps,
  readOnlyForm,
  onChange,
  constEditor,
  processId,
  sourcePicker,
  hideConst,
}: {
  field: FormField;
  /** pole ma opis dla AI „jak ma wyglądać”: stała wartość się z nim wyklucza */
  hideConst?: boolean;
  steps: SourceStep[];
  /** proces, którego dane czytają pola (włącza źródło „Dane zdarzenia”) */
  processId?: string;
  /** formularz tylko do odczytu: człowiek niczego nie zmienia, więc nie ma opcji „można zmienić” */
  readOnlyForm: boolean;
  onChange: (patch: Partial<FormField>) => void;
  /** edytor stałej wartości dla tabeli (wiersze); inne rodzaje mają zwykłe pole wartości */
  constEditor?: ReactNode;
  /** wybór źródła ze schematu procesu (krok, pole, dane agenta, odpowiedź narzędzia, dane zdarzenia) */
  sourcePicker?: FieldSourcePicker;
}) {
  const t = useT();
  const tab = tabOf(field);
  const [picking, setPicking] = useState(false);
  const choose = (next: Tab) => {
    if (next === tab) return;
    if (next === "ai") return onChange({ source: "manual", ai: true });
    onChange({
      source: next,
      ai: false,
      ...(next === "system" ? { part: SYSTEM_PARTS.includes(field.part ?? "summary") ? field.part : "error_message" } : {}),
      ...(next === "step" ? { part: SYSTEM_PARTS.includes(field.part ?? "summary") ? (field.type === "table" ? "table" : "summary") : field.part } : {}),
      ...(next === "input" ? { path: field.path ?? "" } : {}),
    });
    // wybór ze schematu procesu otwiera dopiero kliknięcie przycisku: zmiana zakładki strzałkami albo po fokusie
    // nie może sama otwierać okna
  };
  const tooLong = (field.prompt ?? "").length > AI_PROMPT_MAX;
  return (
    <fieldset className="space-y-3 rounded-lg border border-border p-2.5">
      <legend className="px-1 text-xs text-muted">{t("form.source")}</legend>
      <Segmented
        label={t("form.source")}
        value={tab}
        onChange={choose}
        options={[
          // tylko do odczytu: człowiek niczego nie wpisze, więc „Wpisze człowiek” nie ma sensu
          ...(readOnlyForm ? [] : [{ value: "manual" as const, label: t("form.source.manual") }]),
          { value: "step", label: t("form.source.step") },
          ...(processId ? [{ value: "input" as const, label: t("form.source.input") }] : []),
          ...(hideConst ? [] : [{ value: "const" as const, label: t("form.source.const") }]),
          { value: "system", label: t("form.source.system") },
          { value: "ai", label: t("form.source.ai") },
        ]}
      />
      {(tab === "step" || tab === "input") &&
        (sourcePicker ? (
          <div className="space-y-1">
            <p className="text-sm text-muted">{t("form.source.pick")}</p>
            <Button onClick={() => setPicking(true)} aria-label={`${t("form.source.pick")}: ${field.label}`} className="h-auto max-w-full justify-start text-left">
              <Search size={14} aria-hidden className="shrink-0" />
              <span className="min-w-0 whitespace-normal break-words">{sourcePicker.describe(field)}</span>
            </Button>
            {picking &&
              sourcePicker.render({
                open: true,
                onClose: () => setPicking(false),
                field,
                onPick: (patch) => {
                  onChange(patch);
                  setPicking(false);
                },
              })}
          </div>
        ) : (
          steps.length === 0 && <p className="text-xs text-muted">{t("form.source.no_steps")}</p>
        ))}
      {tab === "system" && <ChoiceList label={t("form.source.system_pick")} value={field.part ?? "error_message"} onChange={(p) => onChange({ part: p as SourcePart })} choices={SYSTEM_PARTS.map((p) => ({ value: p, label: t(`form.source.system.${p}`) }))} />}
      {tab === "const" && field.type === "table" && constEditor}
      {tab === "const" && OPTION_TYPES.includes(field.type) && <ConstOptions field={field} onChange={onChange} />}
      {tab === "const" && field.type !== "table" && field.type !== "info" && !OPTION_TYPES.includes(field.type) && <InputField label={t("form.source.value")} value={field.value ?? ""} onChange={(value) => onChange({ value })} />}
      {tab === "ai" && <TextArea label={t("form.source.prompt")} value={field.prompt ?? ""} onChange={(prompt) => onChange({ prompt })} rows={4} error={tooLong ? t("form.source.prompt_too_long", { max: AI_PROMPT_MAX }) : undefined} />}
      {!readOnlyForm && <Switch checked={field.editable !== false} onChange={(editable) => onChange({ editable })} label={t("form.source.editable")} />}
    </fieldset>
  );
}
