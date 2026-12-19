// SPDX-License-Identifier: LicenseRef-ABPM
import { useLocalized } from "./fieldTranslations";

/** Tekst pola w języku użytkownika (bez tłumaczenia: oryginał), do użycia tam, gdzie nie ma miejsca na hak. */
export function LocalizedText({ refKey, fallback }: { refKey: string; fallback: string }) {
  return <>{useLocalized(refKey, fallback)}</>;
}
