// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { externalEffects, forkBody, joinOf } from "../forks";
import { computeLayout, overlaps } from "../layout";
import { connectSteps, detachStep, insertStep, nextOf, type ProcessSpec } from "../processApi";

const BASE: ProcessSpec = {
  name: "Zamówienie",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [
    { id: "s1", pool: "p1", kind: "task", title: "Przyjęcie", instructions: "x", max_rounds: 3 },
    { id: "s2", pool: "p1", kind: "end", title: "Koniec", instructions: "", max_rounds: 3 },
  ],
  edges: [{ id: "e1", source: "s1", target: "s2", kind: "next", condition: "" }],
  start: "s1",
};

/** Proces z parą dodaną na przejściu i dwiema gałęziami po jednym zadaniu. */
function forked() {
  const made = insertStep(BASE, { edge: "e1", pool: "p1" }, "fork", "Rozdziel", undefined, "Połącz")!;
  const fork = made.id;
  const join = joinOf(made.spec, fork)!.id;
  const first = insertStep(made.spec, { after: fork, pool: "p1" }, "task", "Magazyn")!;
  const second = insertStep(first.spec, { after: fork, pool: "p1" }, "service_call", "Wyślij do kuriera")!;
  return { spec: second.spec, fork, join, a: first.id, b: second.id };
}

const targets = (spec: ProcessSpec, id: string) => nextOf(spec, id).map((e) => e.target);

describe("rozdziel i połącz", () => {
  it("dodanie „Rozdziel” od razu dodaje „Połącz” między nim a następnym krokiem", () => {
    const made = insertStep(BASE, { edge: "e1", pool: "p1" }, "fork", "Rozdziel", undefined, "Połącz")!;
    const join = joinOf(made.spec, made.id)!;
    expect(join).toMatchObject({ kind: "join", title: "Połącz" });
    expect(targets(made.spec, "s1")).toEqual([made.id]);
    expect(targets(made.spec, made.id)).toEqual([join.id]);
    expect(targets(made.spec, join.id)).toEqual(["s2"]);
  });

  it("każdy krok dodany pod „Rozdziel” to osobna gałąź do „Połącz”, bez drogi na skróty", () => {
    const { spec, fork, join, a, b } = forked();
    expect(targets(spec, fork)).toEqual([a, b]);
    expect(targets(spec, a)).toEqual([join]);
    expect(targets(spec, b)).toEqual([join]);
    expect(forkBody(spec, fork).map((s) => s.id)).toEqual([a, b]);
    expect(externalEffects(spec, fork).map((s) => s.title)).toEqual(["Wyślij do kuriera"]);
  });

  it("gałęzie stoją obok siebie, a „Połącz” pod nimi", () => {
    const { spec, join, a, b } = forked();
    const layout = computeLayout(spec);
    const [ra, rb, rj] = [a, b, join].map((id) => layout.steps.get(id)!.rect);
    expect(ra!.y).toBe(rb!.y);
    expect(overlaps(ra!, rb!)).toBe(false);
    expect(rj!.y).toBeGreaterThan(ra!.y);
  });

  it("strzałka z „Rozdziel” dodaje przejście zamiast zastępować istniejące", () => {
    const { spec, fork, join } = forked();
    const next = connectSteps(spec, fork, join, "next")!;
    expect(targets(next, fork)).toHaveLength(3);
  });

  it("usunięcie ostatniej gałęzi usuwa parę, usunięcie „Połącz” pustej pary też", () => {
    const { spec, fork, join, a, b } = forked();
    const one = detachStep(spec, a);
    expect(one.steps.some((s) => s.id === fork)).toBe(true);
    const made = insertStep(BASE, { edge: "e1", pool: "p1" }, "fork", "Rozdziel", undefined, "Połącz")!;
    for (const id of [made.id, joinOf(made.spec, made.id)!.id]) {
      const gone = detachStep(made.spec, id);
      expect(gone.steps.map((s) => s.id)).toEqual(["s1", "s2"]);
      expect(targets(gone, "s1")).toEqual(["s2"]);
    }
    const rest = detachStep(one, join);
    expect(rest.steps.map((s) => s.id)).toEqual(["s1", "s2", b]);
    expect(targets(rest, "s1")).toEqual([b]);
    expect(targets(rest, b)).toEqual(["s2"]);
  });
});
