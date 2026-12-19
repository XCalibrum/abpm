// SPDX-License-Identifier: LicenseRef-ABPM
import { Segmented, type SegmentedOption } from "@/modules/design_system";
import { type Locale, setLocale, useLanguages, useLocale, useT } from "@/shared/i18n";
import { savedLocally } from "@/shared/saveStatus";

/**
 * Endonimy — każdy język zapisany w swoim języku ("polski", "English").
 * Etykiety są deterministyczne: nie zależą od locale przeglądarki (DisplayNames
 * dostajemy w locale danego języka), więc użytkownik zawsze znajduje swój język
 * bez tłumaczenia — to rekomendowane podejście dla language pickerów.
 * Wszystkie etykiety mają wielki inicjał („Polski", „English") — spójny wygląd
 * przełącznika; dla pism bez wielkich liter (中文, العربية) title-case jest no-opem.
 */
/** Wielki inicjał: "polski" → "Polski". */
const titleCase = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/**
 * Przełącznik języka UI: kontrolka `Segmented` z design_system (AGENT-COMMON §7 — zakaz
 * `<select>`). Opcje pochodzą z rejestru AVAILABLE_LOCALES, więc dodanie locale
 * w i18n.ts dodaje opcję tutaj bez zmian w tym komponencie. Przy setkach locale
 * warto rozważyć PickerField (przewijana lista) — rejestr i negocjacja zostają te same.
 */
export function LocaleSwitcher({ inline = false }: { inline?: boolean }) {
  const locale = useLocale();
  const t = useT();
  const languages = useLanguages();
  // dwa języki główne, a wybrany dodatkowy (z Ustawień) zostaje na liście, żeby dało się z niego wrócić
  const main = languages.filter((l) => l.slot !== null || l.code === locale);
  const options: SegmentedOption<Locale>[] = main.map((l) => ({ value: l.code, label: titleCase(l.name) }));
  const control = <Segmented value={locale} options={options} onChange={(next) => { setLocale(next); savedLocally(); }} label={t("ui.language")} />;
  return inline ? control : <div className="absolute right-3 top-3 z-30">{control}</div>;
}