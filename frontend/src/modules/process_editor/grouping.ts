// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useMemo, useState } from "react";
import type { ProcessSpec, StepKind } from "./processApi";

/**
 * Grupowanie na schemacie (tylko widok, definicja się nie zmienia): łańcuch co najmniej 2 kolejnych kroków tego
 * samego rodzaju w tym samym torze, połączonych jednym przejściem „dalej” bez rozgałęzień, rysuje się jako jeden
 * bloczek „Zapisz do obiektu ×3”. Bloczek grupy to pierwszy krok łańcucha, wyjścia ostatniego wychodzą z niego.
 */
export interface StepGroup {
  /** id pierwszego kroku (bloczek grupy i klucz zapamiętanego stanu) */
  id: string;
  ids: string[];
  kind: StepKind;
}

/** grupują się akcje (zapis i odczyt obiektu, publikacja, uruchomienie procesu), a nie zadania agentów, bramki i końce */
export const GROUPABLE: StepKind[] = ["object_save", "object_read", "service_call", "script", "publish", "subprocess"];

export function findGroups(spec: ProcessSpec): StepGroup[] {
  const out = new Map<string, typeof spec.edges>();
  const into = new Map<string, typeof spec.edges>();
  for (const e of spec.edges) {
    out.set(e.source, [...(out.get(e.source) ?? []), e]);
    into.set(e.target, [...(into.get(e.target) ?? []), e]);
  }
  const byId = new Map(spec.steps.map((s) => [s.id, s]));
  // krok `id` łączy się z następnym w grupę: jedno wyjście („dalej”), następny ma jedno wejście, ten sam rodzaj i tor
  const link = (id: string): string | null => {
    const s = byId.get(id);
    const outs = out.get(id) ?? [];
    if (!s || !GROUPABLE.includes(s.kind) || outs.length !== 1 || outs[0]!.kind !== "next") return null;
    const next = byId.get(outs[0]!.target);
    if (!next || next.id === id || next.kind !== s.kind || next.pool !== s.pool || next.id === spec.start) return null;
    return (into.get(next.id) ?? []).length === 1 ? next.id : null;
  };
  const linked = new Set(spec.steps.map((s) => link(s.id)).filter((x): x is string => !!x));
  const groups: StepGroup[] = [];
  for (const s of spec.steps) {
    if (linked.has(s.id)) continue; // środek łańcucha, grupę zaczyna pierwszy krok
    const ids = [s.id];
    const seen = new Set(ids);
    for (let next = link(s.id); next && !seen.has(next); next = link(next)) {
      ids.push(next);
      seen.add(next);
    }
    if (ids.length >= 2) groups.push({ id: s.id, ids, kind: s.kind });
  }
  return groups;
}

/** Definicja do rysowania: zwinięte grupy jako pierwszy krok, wyjścia ostatniego kroku wychodzą z pierwszego. */
export function collapseGroups(spec: ProcessSpec, groups: StepGroup[]): ProcessSpec {
  if (!groups.length) return spec;
  const hidden = new Set(groups.flatMap((g) => g.ids.slice(1)));
  const lastToFirst = new Map(groups.map((g) => [g.ids[g.ids.length - 1]!, g.id]));
  const edges = spec.edges
    .filter((e) => !(hidden.has(e.target) || (hidden.has(e.source) && !lastToFirst.has(e.source))))
    .map((e) => (lastToFirst.has(e.source) ? { ...e, source: lastToFirst.get(e.source)! } : e));
  return { ...spec, steps: spec.steps.filter((s) => !hidden.has(s.id)), edges };
}

/** Grupy zwinięte: ręczny wybór ma pierwszeństwo, bez niego grupa rozwija się sama od progu powiększenia. */
export function collapsedOf(groups: StepGroup[], manual: Record<string, "open" | "closed">, autoOpen: boolean): StepGroup[] {
  return groups.filter((g) => (manual[g.id] ? manual[g.id] === "closed" : !autoOpen));
}

/** Powiększenie, od którego grupy rozwijają się same. */
export const GROUP_ZOOM = 1.3;

export const groupsKey = (processId: string) => `abpm.groups.${processId}`;

function readManual(processId: string): Record<string, "open" | "closed"> {
  try {
    const raw = window.localStorage.getItem(groupsKey(processId));
    const v = raw ? (JSON.parse(raw) as unknown) : null;
    return v && typeof v === "object" ? (v as Record<string, "open" | "closed">) : {};
  } catch {
    return {};
  }
}

/** Grupy procesu i ręczne rozwinięcie (pamiętane per proces w przeglądarce). */
export function useGroups(processId: string, spec: ProcessSpec) {
  const groups = useMemo(() => findGroups(spec), [spec]);
  const [manual, setManual] = useState(() => readManual(processId));
  const toggle = useCallback(
    (id: string, open: boolean) =>
      setManual((cur) => {
        const next = { ...cur, [id]: open ? ("open" as const) : ("closed" as const) };
        try {
          window.localStorage.setItem(groupsKey(processId), JSON.stringify(next));
        } catch {
          /* bez pamięci przeglądarki stan tylko na tę wizytę */
        }
        return next;
      }),
    [processId],
  );
  return { groups, manual, toggle };
}
