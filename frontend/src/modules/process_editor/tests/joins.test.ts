// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { joinOf } from "../forks";
import { setParallel, syncJoins } from "../joins";
import { connectSteps, insertStep, STEP_KINDS, type ProcessSpec } from "../processApi";

const step = (id: string, kind = "task") => ({ id, pool: "p1", kind, title: id, instructions: "", max_rounds: 3 });
const edge = (source: string, target: string, condition = "") => ({ id: `${source}-${target}`, source, target, kind: "next", condition });
const spec = (steps: ReturnType<typeof step>[], edges: ReturnType<typeof edge>[]) => ({ pools: [{ id: "p1", agent_id: "a1", name: "A" }], steps, edges, start: "g" }) as unknown as ProcessSpec;

const targets = (s: ProcessSpec, id: string) => s.edges.filter((e) => e.source === id && e.kind === "next").map((e) => e.target);
/** Bramka z dwiema gałęziami, które schodzą się na kroku „m”. */
const merged = () => spec([step("g", "gate"), step("a"), step("b"), step("m")], [edge("g", "a", "tak"), edge("g", "b"), edge("a", "m"), edge("b", "m")]);

describe("„Połącz” stawiane przez system", () => {
  it("nie ma „Rozdziel” ani „Połącz” w palecie", () => {
    expect(STEP_KINDS).not.toContain("fork");
    expect(STEP_KINDS).not.toContain("join");
  });

  it("„wszystkie naraz”: „Połącz” staje tam, gdzie gałęzie się schodzą, a warunki znikają", () => {
    const out = setParallel(merged(), "g", true);
    const join = joinOf(out, "g")!.id;
    expect(targets(out, "a")).toEqual([join]);
    expect(targets(out, "b")).toEqual([join]);
    expect(targets(out, join)).toEqual(["m"]);
    expect(out.edges.filter((e) => e.source === "g").map((e) => e.condition)).toEqual(["", ""]);
  });

  it("powrót do „jednej drogi” usuwa „Połącz”", () => {
    const out = setParallel(setParallel(merged(), "g", true), "g", false);
    expect(out.steps.map((s) => s.kind)).toEqual(["gate", "task", "task", "task"]);
    expect(targets(out, "a")).toEqual(["m"]);
    expect(targets(out, "b")).toEqual(["m"]);
  });

  it("bramka przed jednym krokiem: „Połącz” zaraz pod nią, nowy krok to gałąź", () => {
    const one = setParallel(spec([step("g", "gate"), step("m")], [edge("g", "m")]), "g", true);
    const join = joinOf(one, "g")!.id;
    expect(targets(one, "g")).toEqual([join]);
    expect(targets(one, join)).toEqual(["m"]);
  });

  it("strzałki z gałęzi do dalszego kroku przesuwają „Połącz” przed ten krok", () => {
    const start = setParallel(spec([step("g", "gate"), step("x"), step("m")], [edge("g", "x"), edge("x", "m")]), "g", true);
    const first = insertStep(start, { after: "g", pool: "p1" }, "task", "A")!;
    const second = insertStep(first.spec, { after: "g", pool: "p1" }, "task", "B")!;
    const join = joinOf(second.spec, "g")!.id;
    // gałąź A prowadzi wprost do „m”, za „x”, które stoi po „Połącz”
    const next = syncJoins(second.spec, connectSteps(second.spec, first.id, "m")!);
    expect(targets(next, first.id)).toEqual([join]);
    expect(targets(next, second.id)).toEqual(["x"]);
    expect(targets(next, "x")).toEqual([join]);
    expect(targets(next, join)).toEqual(["m"]);
  });

  it("gałęzie bez wspólnego kroku dostają „Połącz” na końcu", () => {
    const out = setParallel(spec([step("g", "gate"), step("a"), step("b")], [edge("g", "a"), edge("g", "b")]), "g", true);
    const join = joinOf(out, "g")!.id;
    expect(targets(out, "a")).toEqual([join]);
    expect(targets(out, "b")).toEqual([join]);
    expect(targets(out, join)).toEqual([]);
  });
});
