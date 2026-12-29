// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { scrollRange } from "../CanvasScrollbars";
import { computeLayout, overlaps } from "../layout";
import type { ProcessSpec } from "../processApi";

const step = (id: string, pool = "p1", kind = "task") => ({ id, pool, kind, title: id, instructions: "", max_rounds: 3 }) as ProcessSpec["steps"][number];
const edge = (source: string, target: string, kind = "next") => ({ id: `${source}-${target}`, source, target, kind, condition: "" }) as ProcessSpec["edges"][number];

const SPEC = {
  name: "Zgłoszenia",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }, { id: "p2", name: "", agent_id: "a2" }],
  steps: [step("a"), step("g", "p1", "gate"), step("b"), step("c", "p2"), step("z", "p2", "end")],
  edges: [edge("a", "g"), edge("g", "b"), edge("g", "c"), edge("b", "z"), edge("c", "z"), edge("c", "a", "rework")],
  start: "a",
} as ProcessSpec;

describe("Układ poziomy", () => {
  const flat = computeLayout(SPEC, new Set(), new Set(), true);

  it("kroki idą w prawo, pule leżą jedna pod drugą, karty się nie nakładają", () => {
    const at = (id: string) => flat.steps.get(id)!.rect;
    expect(at("g").x).toBeGreaterThan(at("a").x + at("a").w);
    expect(at("z").x).toBeGreaterThan(at("c").x + at("c").w);
    expect([at("a").w, at("a").h]).toEqual([216, 64]);
    const [first, second] = flat.pools;
    expect(second!.rect.y).toBeGreaterThan(first!.rect.y + first!.rect.h);
    expect(second!.rect.x).toBe(first!.rect.x);
    const rects = [...flat.steps.values()].map((p) => p.rect);
    expect(rects.some((a, i) => rects.some((b, j) => i < j && overlaps(a, b)))).toBe(false);
    expect(flat.start!.rect.x + flat.start!.rect.w).toBeLessThan(at("a").x);
    expect(flat.width).toBeGreaterThan(flat.height);
  });

  it("pasek pojawia się dopiero, gdy część procesu jest poza ekranem", () => {
    expect(scrollRange(10, 500, 800)).toBeNull();
    expect(scrollRange(0, 1600, 800)).toEqual({ total: 1600, start: 0, size: 0.5 });
    expect(scrollRange(-800, 1600, 800)).toEqual({ total: 1600, start: 0.5, size: 0.5 });
  });
});
