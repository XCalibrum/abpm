// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Filtr z wieloma wartościami trzyma je w jednym napisie („a|b”, "" = wszystkie). Dzięki temu zapisane widoki,
 * ciasteczko filtrów i adres strony wyglądają tak samo jak przy jednej wartości.
 */
export const VALUE_SEP = "|";

export const splitValues = (value: string | null | undefined): string[] => (value ?? "").split(VALUE_SEP).filter(Boolean);

export const joinValues = (values: readonly string[]): string => values.join(VALUE_SEP);

export const toggleValue = (value: string | null | undefined, one: string, on?: boolean): string => {
  const chosen = splitValues(value);
  const add = on ?? !chosen.includes(one);
  const rest = chosen.filter((v) => v !== one);
  return joinValues(add ? [...rest, one] : rest);
};
