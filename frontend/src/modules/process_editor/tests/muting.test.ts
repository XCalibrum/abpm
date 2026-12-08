// SPDX-License-Identifier: LicenseRef-ABPM
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { computeMuted, errorRoots, pruneRoots, unmuteRoots } from "../muting";
import type { EdgeKind, ProcessSpec, Step } from "../processApi";
import { DIM_DEFAULT, mutedKey, useMuted } from "../useMuted";

const step = (id: string, kind: Step["kind"] = "task"): Step => ({ id, pool: "p1", kind, title: id, instructions: "", max_rounds: 3 });
const edge = (id: string, source: string, target: string, kind: EdgeKind = "next") => ({ id, source, target, kind, condition: "" });
const spec = (steps: Step[], edges: ReturnType<typeof edge>[], start = "a"): ProcessSpec => ({
  name: "P",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "x" }],
  steps,
  edges,
  start,
});
const sorted = (s: Set<string>) => [...s].sort();

// a → g (bramka) ─ok→ b → m → end
//                └ko→ c → m
const BRANCH = spec(
  [step("a"), step("g", "gate"), step("b"), step("c"), step("m"), step("end", "end")],
  [edge("ag", "a", "g"), edge("gb", "g", "b"), edge("gc", "g", "c"), edge("bm", "b", "m"), edge("cm", "c", "m"), edge("me", "m", "end")],
);

describe("wygaszanie ścieżek", () => {
  it("ścieżka liniowa gaśnie do końca, start zostaje", () => {
    const s = spec([step("a"), step("b"), step("end", "end")], [edge("ab", "a", "b"), edge("be", "b", "end")]);
    const m = computeMuted(s, ["ab"]);
    expect(sorted(m.edges)).toEqual(["ab", "be"]);
    expect(sorted(m.steps)).toEqual(["b", "end"]);
  });

  it("jedna gałąź bramki gaśnie do scalenia, krok wspólny i bramka zostają", () => {
    const m = computeMuted(BRANCH, ["gc"]);
    expect(sorted(m.edges)).toEqual(["cm", "gc"]);
    expect(sorted(m.steps)).toEqual(["c"]);
  });

  it("obie gałęzie wygaszone: gaśnie też krok wspólny i dalej, bramka zostaje", () => {
    const m = computeMuted(BRANCH, ["gb", "gc"]);
    expect(sorted(m.steps)).toEqual(["b", "c", "end", "m"]);
    expect(m.steps.has("g")).toBe(false);
    expect(m.edges.has("ag")).toBe(false);
  });

  it("przewód błędu gasi ścieżkę błędu", () => {
    const s = spec(
      [step("a"), step("b"), step("err"), step("end", "end"), step("fail", "end")],
      [edge("ab", "a", "b"), edge("be", "b", "end"), edge("ax", "a", "err", "error"), edge("xf", "err", "fail")],
    );
    const m = computeMuted(s, errorRoots(s));
    expect(sorted(m.steps)).toEqual(["err", "fail"]);
    expect(m.steps.has("b")).toBe(false);
  });

  it("zwrot do poprawki na wygaszonej ścieżce gaśnie razem z pętlą", () => {
    // a → b → c → end, c ─rework→ b
    const s = spec(
      [step("a"), step("b"), step("c"), step("end", "end")],
      [edge("ab", "a", "b"), edge("bc", "b", "c"), edge("ce", "c", "end"), edge("cb", "c", "b", "rework")],
    );
    const m = computeMuted(s, ["ab"]);
    expect(sorted(m.steps)).toEqual(["b", "c", "end"]);
    expect(sorted(m.edges)).toEqual(["ab", "bc", "cb", "ce"]);
  });

  it("sam zwrot nie gasi kroku, do którego wchodzi widoczny przewód", () => {
    const s = spec(
      [step("a"), step("b"), step("c"), step("end", "end")],
      [edge("ab", "a", "b"), edge("bc", "b", "c"), edge("ce", "c", "end"), edge("cb", "c", "b", "rework")],
    );
    const m = computeMuted(s, ["cb"]);
    expect(sorted(m.edges)).toEqual(["cb"]);
    expect(m.steps.size).toBe(0);
  });

  it("cykl bez wejścia nie gaśnie sam z siebie, start nigdy", () => {
    const s = spec(
      [step("a"), step("b"), step("x"), step("y")],
      [edge("ab", "a", "b"), edge("ba", "b", "a", "rework"), edge("xy", "x", "y"), edge("yx", "y", "x")],
    );
    expect(computeMuted(s, []).steps.size).toBe(0);
    const m = computeMuted(s, ["ab"]);
    expect(sorted(m.steps)).toEqual(["b"]);
    expect(m.steps.has("a")).toBe(false);
    expect(m.steps.has("x")).toBe(false);
  });

  it("wynik nie zależy od kolejności korzeni", () => {
    expect(sorted(computeMuted(BRANCH, ["gc", "gb"]).steps)).toEqual(sorted(computeMuted(BRANCH, ["gb", "gc"]).steps));
  });

  it("pokaż na przewodzie wygaszonym pośrednio usuwa korzeń przodka", () => {
    const roots = ["gc"];
    expect(computeMuted(BRANCH, roots).edges.has("cm")).toBe(true);
    const next = unmuteRoots(BRANCH, roots, "cm");
    expect(next).toEqual([]);
    expect(computeMuted(BRANCH, next).edges.size).toBe(0);
  });

  it("pokaż za scaleniem zdejmuje oba korzenie, inne zostają", () => {
    const s = spec(
      [...BRANCH.steps, step("err"), step("fail", "end")],
      [...BRANCH.edges, edge("ax", "a", "err", "error"), edge("xf", "err", "fail")],
    );
    const roots = ["gb", "gc", "ax"];
    expect(computeMuted(s, roots).edges.has("me")).toBe(true);
    expect(unmuteRoots(s, roots, "me")).toEqual(["ax"]);
    expect(unmuteRoots(s, roots, "gb")).toEqual(["gc", "ax"]);
  });

  it("nieznane id przewodów są odrzucane", () => {
    expect(pruneRoots(BRANCH, ["gc", "nie-ma", "ag"])).toEqual(["gc", "ag"]);
    expect(computeMuted(BRANCH, ["nie-ma"]).edges.size).toBe(0);
  });
});

describe("useMuted", () => {
  it("zapamiętuje korzenie per proces i poziom globalnie, odrzuca nieznane", () => {
    window.localStorage.setItem(mutedKey("p"), JSON.stringify(["gc", "stare"]));
    const { result, unmount } = renderHook(() => useMuted("p", BRANCH));
    expect(result.current.roots).toEqual(["gc"]);
    expect(result.current.dimLevel).toBe(DIM_DEFAULT);
    act(() => void result.current.toggle("gb"));
    act(() => result.current.setDimLevel(0.9));
    expect(result.current.dimLevel).toBe(0.6);
    expect(result.current.muted.steps.has("m")).toBe(true);
    unmount();
    const again = renderHook(() => useMuted("p", BRANCH));
    expect(again.result.current.roots).toEqual(["gc", "gb"]);
    expect(again.result.current.dimLevel).toBe(0.6);
    act(() => void again.result.current.toggle("me"));
    expect(again.result.current.roots).toEqual([]);
    expect(window.localStorage.getItem(mutedKey("p"))).toBeNull();
    expect(renderHook(() => useMuted("q", BRANCH)).result.current.roots).toEqual([]);
    window.localStorage.clear();
  });

  it("działa bez dostępu do pamięci przeglądarki", () => {
    const spy = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const set = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const { result } = renderHook(() => useMuted("p", BRANCH));
    act(() => void result.current.toggle("gc"));
    expect(result.current.muted.steps.has("c")).toBe(true);
    spy.mockRestore();
    set.mockRestore();
  });
});
