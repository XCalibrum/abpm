// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { mockApi, renderApp, ADMIN } from "@/test/utils";
import { pillSpot } from "../CheckpointLines";
import { above, cut, liftLines, linePositions, nearest } from "../checkpoints";
import { viewMapping } from "../checkpointView";
import { computeLayout } from "../layout";
import { ProcessCanvas } from "../ProcessCanvas";
import { removeStep, type Checkpoint, type ProcessSpec } from "../processApi";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(() => installFlowPolyfills());

const point = (after: string[], id = "k1"): Checkpoint => ({ id, title: "Kontrola", after, instructions: "", agent_id: null, model: "", assignees: { user_ids: [], group_ids: [] } as never, notify: false });
const step = (id: string, pool = "p1", kind = "task") => ({ id, pool, kind, title: id.toUpperCase(), instructions: "x", max_rounds: 3 }) as ProcessSpec["steps"][number];
const next = (source: string, target: string) => ({ id: `${source}-${target}`, source, target, kind: "next" as const, condition: "" });

/** start → a → rozdziel (b w poolu p1, c i d w poolu p2) → połącz → koniec */
const SPEC: ProcessSpec = {
  name: "Faktury",
  description: "",
  pools: [
    { id: "p1", name: "", agent_id: "a1" },
    { id: "p2", name: "", agent_id: "a2" },
  ],
  steps: [step("a"), step("f", "p1", "fork"), step("b"), step("c", "p2"), step("d", "p2"), step("j", "p1", "join"), step("z", "p1", "end")],
  edges: [next("a", "f"), next("f", "b"), next("f", "c"), next("c", "d"), next("b", "j"), next("d", "j"), next("j", "z")],
  start: "a",
};

describe("Punkt kontrolny: linia na grafie", () => {
  it("nad linią są kroki z `after` i ich poprzednicy, a linia przecina każdą drogę", () => {
    const at = point(["b", "c"]);
    expect([...above(SPEC, at)].sort()).toEqual(["a", "b", "c", "f"]);
    expect(cut(SPEC, at).map((e) => e.id).sort()).toEqual(["b-j", "c-d"]);
  });

  it("układ stawia wszystko pod linią niżej i podaje jej przecięcia z przewodami", () => {
    const layout = computeLayout({ ...SPEC, checkpoints: [point(["b", "c"])] });
    const line = layout.lines[0]!;
    for (const id of ["a", "f", "b", "c"]) expect(layout.steps.get(id)!.rect.y + layout.steps.get(id)!.rect.h).toBeLessThan(line.y);
    for (const id of ["d", "j", "z"]) expect(layout.steps.get(id)!.rect.y).toBeGreaterThan(line.y);
    expect(line.crossings).toHaveLength(2);
    expect(line.x1).toBeLessThan(line.x2);
    // etykieta stoi między przecięciami, nie na nich
    expect(line.crossings.every((x) => x < pillSpot(line, 100) || x > pillSpot(line, 100) + 100)).toBe(true);
  });

  it("miejsca dla linii to granice rzędów, bez zajętych", () => {
    const layout = computeLayout(SPEC);
    const free = linePositions(SPEC, layout.steps, null);
    expect(free.length).toBeGreaterThanOrEqual(3);
    expect(free.every((p) => cut(SPEC, p).length > 0)).toBe(true);
    expect(nearest(free, free[2]!.y + 3)).toBe(2);
    const taken = { ...SPEC, checkpoints: [point(free[0]!.after)] };
    expect(linePositions(taken, layout.steps, null)).toHaveLength(free.length - 1);
    expect(linePositions(taken, layout.steps, "k1")).toHaveLength(free.length);
  });

  it("usunięty krok oddaje linię poprzednikom", () => {
    const spec = { ...SPEC, checkpoints: [point(["d"])] };
    const without = liftLines(spec, { ...spec, steps: spec.steps.filter((s) => s.id !== "d") });
    expect(without.checkpoints![0]!.after).toEqual(["c"]);
    expect(removeStep(spec, "d").checkpoints![0]!.after).toEqual(["c"]);
  });

  it("zwinięta grupa zastępuje kroki linii i wraca do nich przy zapisie", () => {
    const mapping = viewMapping(SPEC, [{ id: "c", ids: ["c", "d"] }], new Set());
    expect(mapping.toView(["d"])).toEqual(["c"]);
    expect(mapping.toReal(["c"])).toEqual(["c", "d"]);
  });
});

describe("Punkt kontrolny na kanwie", () => {
  const draw = (spec: ProcessSpec, onChange = vi.fn(), onOpenCheckpoint = vi.fn()) => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    renderApp(<ProcessCanvas processId="w1" spec={spec} pools={[]} issues={[]} onChange={onChange} onOpenStep={() => undefined} onOpenPool={() => undefined} onOpenStart={() => undefined} onOpenCheckpoint={onOpenCheckpoint} />);
    return { onChange, onOpenCheckpoint };
  };

  it("klik w paletę dodaje linię w ostatnim wolnym miejscu", async () => {
    const { onChange } = draw(SPEC);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Dodaj punkt kontrolny" }));
    const added = (onChange.mock.calls[0]![0] as ProcessSpec).checkpoints!;
    expect(added).toHaveLength(1);
    expect([...above(SPEC, added[0]!)]).toContain("j");
  });

  it("linia otwiera ustawienia, strzałki ją przesuwają, kosz usuwa z możliwością cofnięcia", async () => {
    const spec = { ...SPEC, checkpoints: [point(["a"])] };
    const { onChange, onOpenCheckpoint } = draw(spec);
    const label = await screen.findByRole("button", { name: /Punkt kontrolny „Kontrola”: otwórz/ });
    fireEvent.click(label);
    expect(onOpenCheckpoint).toHaveBeenCalledWith("k1");
    fireEvent.keyDown(label, { key: "ArrowDown" });
    await waitFor(() => expect(onChange).toHaveBeenCalled());
    expect((onChange.mock.calls[0]![0] as ProcessSpec).checkpoints![0]!.after).not.toEqual(["a"]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Usuń punkt kontrolny „Kontrola”" }));
    expect((onChange.mock.calls[1]![0] as ProcessSpec).checkpoints).toEqual([]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Cofnij" }));
    expect((onChange.mock.calls[2]![0] as ProcessSpec).checkpoints).toHaveLength(1);
  });
});
