// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";

/** Wpisane, a niewysłane odpowiedzi. Trzyma je skrzynka zadań, żeby przejście do innego zadania nic nie gubiło. */
export type Kept = Map<string, unknown>;

/** Jak `useState`, ale z pamięcią pod kluczem, która przeżywa odmontowanie formularza. */
export function useKept<T>(kept: Kept | undefined, key: string, initial: () => T) {
  const [value, setValue] = useState<T>(() => (kept?.has(key) ? (kept.get(key) as T) : initial()));
  useEffect(() => {
    kept?.set(key, value);
  }, [kept, key, value]);
  return [value, setValue] as const;
}
