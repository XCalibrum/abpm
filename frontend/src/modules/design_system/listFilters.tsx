// SPDX-License-Identifier: LicenseRef-ABPM
import { X } from "lucide-react";
import { useCallback } from "react";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import type { ListFilter } from "./FolderView";
import { PickerChoiceField, usePage, type PickerSource } from "./PickerField";
import { Segmented } from "./Segmented";

/** Filtr „Wszystkie / Tak / Nie”: wartość parametru to "", "true" albo "false". */
export function yesNoFilter(t: ReturnType<typeof useT>, id: string, label: string): ListFilter<never> {
  return {
    id,
    label,
    summary: (v) => `${label}: ${t(v === "true" ? "list.filter.yes" : "list.filter.no")}`,
    assistant: { options: [{ value: "", label: t("list.filter.all") }, { value: "true", label: t("list.filter.yes") }, { value: "false", label: t("list.filter.no") }] },
    control: (value, onChange) => (
      <Segmented<string>
        chips
        label={label}
        value={value}
        onChange={onChange}
        options={[
          { value: "", label: t("list.filter.all") },
          { value: "true", label: t("list.filter.yes") },
          { value: "false", label: t("list.filter.no") },
        ]}
      />
    ),
  };
}

/** Dla czatu na ekranie: nazwa albo id elementu biblioteki → id. Szuka z prawami człowieka, jak okno wyboru. */
export function entityResolver<T>(source: PickerSource<T>, failed: (name: string) => string): (text: string) => Promise<string> {
  return async (text) => {
    if (!text) return "";
    const sep = source.path.includes("?") ? "&" : "?";
    const find = async (query: string) => (await api<{ items: T[] }>(`${source.path}${sep}${query}`)).items.map(source.toItem);
    const found = await find(`q=${encodeURIComponent(text)}&limit=20`);
    const needle = text.toLocaleLowerCase("pl");
    const exact = found.filter((x) => x.label.toLocaleLowerCase("pl") === needle);
    const one = exact.length === 1 ? exact[0] : found.length === 1 ? found[0] : (await find(`ids=${encodeURIComponent(text)}&limit=1`)).find((x) => x.id === text);
    if (!one) throw new Error(failed(text));
    return one.id;
  };
}

/** Wybór elementu z biblioteki, która może urosnąć (okno z szukaniem i stronami), z usunięciem filtra. */
export function EntityFilter<T>({ label, source, value, onChange, noneLabel }: { label: string; source: PickerSource<T>; value: string; onChange: (id: string) => void; /** napis, gdy nic nie wybrano (domyślnie „Wszystkie”) */ noneLabel?: string }) {
  const t = useT();
  // nazwa wybranego (np. po zastosowaniu zapisanego widoku) przychodzi osobnym zapytaniem po id
  const remember = useCallback(() => undefined, []);
  const { page } = usePage(source, { ids: value, limit: 1 }, !value, remember);
  const current = value && page?.items[0] ? source.toItem(page.items[0]) : null;
  return (
    <span className="flex flex-wrap items-center gap-1">
      <PickerChoiceField label={label} labelHidden modalOnly noneLabel={noneLabel ?? t("list.filter.all")} source={source} value={value || null} currentLabel={current?.id === value ? current.label : undefined} onChange={onChange} empty={<span className="text-muted">{noneLabel ?? t("picker.no_results")}</span>} />
      {value && (
        <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("list.filter.clear", { name: label })} title={t("list.filter.clear", { name: label })} onClick={() => onChange("")}>
          <X size={14} aria-hidden />
        </Button>
      )}
    </span>
  );
}
