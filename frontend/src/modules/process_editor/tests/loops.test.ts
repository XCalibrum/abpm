// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { computeLayout, overlaps } from "../layout";
import { foldLoops, isFoldEdge, loopBody, loopPairs } from "../loops";
import { detachStep, insertStep, moveStep, removeStep, type ProcessSpec } from "../processApi";

const base: ProcessSpec = {
  name: "Quiz",
  description: "",
  pools: [{ id: "a", name: "", agent_id: "ag1" }],
  steps: [
    { id: "s1", pool: "a", kind: "task", title: "Przygotuj", instructions: "", max_rounds: 3 },
    { id: "end", pool: "a", kind: "end", title: "Koniec", instructions: "", max_rounds: 3 },
  ],
  edges: [{ id: "e1", source: "s1", target: "end", kind: "next", condition: "" }],
  start: "s1",
};

/** Pętla wstawiona na przejściu s1 → end, w środku zadanie manualne i zadanie agenta. */
function quiz(): ProcessSpec {
  const withLoop = insertStep(base, { edge: "e1" }, "loop", "Dla każdego słowa")!;
  const toEnd = withLoop.spec.edges.find((e) => e.source === withLoop.id)!;
  const manual = insertStep(withLoop.spec, { edge: toEnd.id }, "manual", "Pytanie")!;
  const after = manual.spec.edges.find((e) => e.source === manual.id)!;
  return insertStep(manual.spec, { edge: after.id, pool: "a" }, "task", "Podpowiedź")!.spec;
}

describe("pętla w definicji", () => {
  it("nowa pętla przychodzi z końcem w poolu systemowym, a kroki wstawia się pomiędzy", () => {
    const spec = quiz();
    const [pair] = loopPairs(spec);
    expect(pair).toBeDefined();
    expect(pair!.loop.pool).toBe("system");
    expect(pair!.end.loop_of).toBe(pair!.loop.id);
    const body = loopBody(spec, pair!.loop.id);
    expect([...body].map((id) => spec.steps.find((s) => s.id === id)?.title).sort()).toEqual(["Podpowiedź", "Pytanie"]);
    // przebieg: s1 → pętla → … → koniec pętli → end
    expect(spec.edges.some((e) => e.source === "s1" && e.target === pair!.loop.id)).toBe(true);
    expect(spec.edges.some((e) => e.source === pair!.end.id && e.target === "end")).toBe(true);
  });

  it("usunięcie początku albo końca zdejmuje całą pętlę, a środek zostaje podłączony", () => {
    const spec = quiz();
    const [pair] = loopPairs(spec);
    for (const id of [pair!.loop.id, pair!.end.id]) {
      const out = detachStep(spec, id);
      expect(out.steps.some((s) => s.kind === "loop" || s.kind === "loop_end")).toBe(false);
      const titles = (from: string): string[] => {
        const next = out.edges.find((e) => e.source === from && e.kind === "next");
        return next ? [out.steps.find((s) => s.id === next.target)!.title, ...titles(next.target)] : [];
      };
      expect(titles("s1")).toEqual(["Pytanie", "Podpowiedź", "Koniec"]);
      expect(removeStep(spec, id).steps.length).toBe(out.steps.length);
    }
  });

  it("początku i końca pętli nie przenosi się przeciąganiem", () => {
    const spec = quiz();
    const [pair] = loopPairs(spec);
    expect(moveStep(spec, pair!.loop.id, { after: "end" })).toBeNull();
    expect(moveStep(spec, pair!.end.id, { before: "s1" })).toBeNull();
  });
});

describe("pętla na schemacie", () => {
  it("pas obejmuje wiersze od początku do końca pętli, przez wszystkie poole", () => {
    const spec = quiz();
    const [pair] = loopPairs(spec);
    const layout = computeLayout(spec);
    const [band] = layout.loops;
    expect(band).toBeDefined();
    const loop = layout.steps.get(pair!.loop.id)!.rect;
    const end = layout.steps.get(pair!.end.id)!.rect;
    expect(band!.rect.y).toBeLessThan(loop.y);
    expect(band!.rect.y + band!.rect.h).toBeGreaterThan(end.y + end.h);
    for (const p of layout.pools) expect(band!.rect.x).toBeLessThan(p.rect.x);
    // kroki poza pętlą leżą poza pasem
    for (const id of ["s1", "end"]) expect(overlaps(layout.steps.get(id)!.rect, band!.rect)).toBe(false);
  });

  it("zwinięta pętla chowa środek, początek prowadzi do końca bez punktu „+”", () => {
    const spec = quiz();
    const [pair] = loopPairs(spec);
    const folded = new Set([pair!.loop.id]);
    const view = foldLoops(spec, folded);
    expect(view.steps.map((s) => s.title)).not.toContain("Pytanie");
    const wire = view.edges.find((e) => e.source === pair!.loop.id)!;
    expect(isFoldEdge(wire.id) && wire.target === pair!.end.id).toBe(true);
    const layout = computeLayout(view, undefined, folded);
    expect(layout.loops[0]?.folded).toBe(true);
    expect(layout.points.some((p) => p.edge === wire.id)).toBe(false);
  });
});
