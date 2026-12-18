// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useMemo, useState } from "react";

/** Zwinięte pule procesu: stan widoku użytkownika (przeglądarka), nie część definicji procesu. */
/** `scope`: pule (domyślnie) albo pętle (`loops`) — ten sam mechanizm, osobny zapis. */
const keyOf = (processId: string, scope = "") => `abpm.process.folded.${scope ? `${scope}.` : ""}${processId}`;

function read(processId: string, scope = ""): string[] {
  try {
    const raw = JSON.parse(localStorage.getItem(keyOf(processId, scope)) ?? "[]") as unknown;
    return Array.isArray(raw) ? raw.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function write(processId: string, ids: string[], scope = ""): void {
  try {
    if (ids.length) localStorage.setItem(keyOf(processId, scope), JSON.stringify(ids));
    else localStorage.removeItem(keyOf(processId, scope));
  } catch {
    /* preferencja tylko na tę sesję */
  }
}

export interface FoldedPools {
  folded: ReadonlySet<string>;
  /** zwiń albo rozwiń jedną pulę */
  toggle: (id: string, fold: boolean) => void;
  /** zwiń wszystkie pule poza `id` (i rozwiń `id`) */
  foldOthers: (id: string, all: string[]) => void;
  /** rozwiń wszystkie pule */
  unfoldAll: () => void;
}

export function useFoldedPools(processId: string, poolIds: string[], scope = ""): FoldedPools {
  const [ids, setIds] = useState<string[]>(() => read(processId, scope));
  const [owner, setOwner] = useState(processId);
  if (owner !== processId) {
    setOwner(processId);
    setIds(read(processId, scope));
  }
  const change = useCallback(
    (next: string[]) => {
      setIds(next);
      write(processId, next, scope);
    },
    [processId, scope],
  );
  const toggle = useCallback((id: string, fold: boolean) => change(fold ? [...ids.filter((x) => x !== id), id] : ids.filter((x) => x !== id)), [ids, change]);
  const foldOthers = useCallback((id: string, all: string[]) => change(all.filter((x) => x !== id)), [change]);
  // pule usunięte z definicji nie zostają zwinięte
  const known = poolIds.join("|");
  const folded = useMemo(() => new Set(ids.filter((x) => known.split("|").includes(x))), [ids, known]);
  const unfoldAll = useCallback(() => change([]), [change]);
  return { folded, toggle, foldOthers, unfoldAll };
}
