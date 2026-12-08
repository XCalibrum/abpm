// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import type { EdgeKind, ProcessSpec, Step } from "../processApi";
import { pickSpec, reachableBefore } from "../reachable";

const step = (id: string, kind: Step["kind"] = "task", pool = "p1"): Step => ({ id, pool, kind, title: id, instructions: "", max_rounds: 3 });
const edge = (id: string, source: string, target: string, kind: EdgeKind = "next") => ({ id, source, target, kind, condition: "" });
const spec = (steps: Step[], edges: ReturnType<typeof edge>[], start = "a"): ProcessSpec => ({
  name: "P",
  description: "",
  pools: [
    { id: "p1", name: "", agent_id: "x" },
    { id: "err", name: "Błąd", agent_id: "x", error: true },
  ],
  steps,
  edges,
  start,
});
const sorted = (s: Set<string>) => [...s].sort();

// a → g (bramka) ─ok→ b → m → end
//                └ko→ c → end
const BRANCH = spec(
  [step("a"), step("g", "gate"), step("b"), step("c"), step("m"), step("end", "end")],
  [edge("ag", "a", "g"), edge("gb", "g", "b"), edge("gc", "g", "c"), edge("bm", "b", "m"), edge("ce", "c", "end"), edge("me", "m", "end")],
);

describe("kroki osiągalne przed blokiem", () => {
  it("bramka: tylko gałąź prowadząca do bloku, bez kroków za nim", () => {
    expect(sorted(reachableBefore(BRANCH, "m"))).toEqual(["a", "b", "g"]);
    expect(sorted(reachableBefore(BRANCH, "end"))).toEqual(["a", "b", "c", "g", "m"]);
    expect(sorted(reachableBefore(BRANCH, "a"))).toEqual([]);
  });

  it("pętla: krok dalej w pętli też leży przed blokiem", () => {
    const loop = spec([step("a"), step("b"), step("r", "review"), step("end", "end")], [edge("ab", "a", "b"), edge("br", "b", "r"), edge("rb", "r", "b", "rework"), edge("re", "r", "end")]);
    expect(sorted(reachableBefore(loop, "b"))).toEqual(["a", "r"]);
  });

  it("krok bez drogi od startu nie jest źródłem", () => {
    const orphan = spec([step("a"), step("x"), step("b"), step("end", "end")], [edge("ab", "a", "b"), edge("xb", "x", "b"), edge("be", "b", "end")]);
    expect(sorted(reachableBefore(orphan, "b"))).toEqual(["a"]);
  });

  it("ścieżka błędu widzi cały główny przebieg i swoje kroki przed blokiem", () => {
    const err = spec(
      [step("a"), step("b"), step("end", "end"), step("h", "task", "err"), step("h2", "review", "err"), step("hz", "end", "err")],
      [edge("ab", "a", "b"), edge("be", "b", "end"), edge("hh", "h", "h2"), edge("hz", "h2", "hz")],
    );
    expect(sorted(reachableBefore(err, "h2"))).toEqual(["a", "b", "end", "h"]);
  });

  it("schemat do wyboru: zostają kroki osiągalne, blok, przewody między nimi i pule z krokami", () => {
    const keep = reachableBefore(BRANCH, "m");
    const picked = pickSpec(BRANCH, "m", keep);
    expect(picked.steps.map((s) => s.id)).toEqual(["a", "g", "b", "m"]);
    expect(picked.edges.map((e) => e.id)).toEqual(["ag", "gb", "bm"]);
    expect(picked.pools.map((p) => p.id)).toEqual(["p1"]);
    expect(picked.start).toBe("a");
  });
});
