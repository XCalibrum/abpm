// SPDX-License-Identifier: LicenseRef-ABPM

interface Held {
  delta?: boolean;
  cursor?: string;
  events: { run_id?: string; seq: number; started_at: string; final?: boolean }[];
}

/**
 * Dokleja do trzymanej osi czasu odpowiedź z samymi zmianami (`delta`): zostają zdarzenia ustalone (`final`),
 * reszta przychodzi od nowa, a unieważnione znikają. Pełna odpowiedź zastępuje wszystko.
 */
export function mergeTimeline<T extends Held>(held: T | null, got: T): T {
  if (!got.delta || !held) return got;
  const key = (e: Held["events"][number]) => `${e.run_id}:${e.seq}`;
  const fresh = new Map(got.events.map((e) => [key(e), e]));
  // kolejność z poprzedniej odpowiedzi zostaje, więc tory z tym samym startem nie zamieniają się miejscami
  const events = held.events.flatMap((e) => {
    const next = fresh.get(key(e));
    fresh.delete(key(e));
    return next ? [next] : e.final ? [e] : [];
  });
  events.push(...fresh.values());
  events.sort((a, b) => Date.parse(a.started_at) - Date.parse(b.started_at));
  return { ...held, ...got, delta: false, events } as T;
}
