// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { computeLayout, gapHeight, LAYOUT, overlaps } from "../layout";
import { connectSteps, detachStep, insertStep, moveStep, moveToPool, removeEdge, removePool, removeStep, updateStep, type ProcessSpec, type Step } from "../processApi";

const step = (id: string, pool: string, kind: Step["kind"], title = id.toUpperCase()): Step => ({ id, pool, kind, title, instructions: "", max_rounds: 3 });
const edge = (id: string, source: string, target: string, kind: "next" | "rework" = "next", condition = "") => ({ id, source, target, kind, condition });

const SPEC: ProcessSpec = {
  name: "P",
  description: "",
  pools: [
    { id: "p1", name: "", agent_id: "a1" },
    { id: "p2", name: "Tester", agent_id: "a2" },
  ],
  steps: [step("s1", "p1", "task"), step("s9", "p2", "end")],
  edges: [edge("e1", "s1", "s9")],
  start: "s1",
};
const pairs = (spec: ProcessSpec) => spec.edges.map((e) => `${e.source}>${e.target}:${e.kind}`).sort();

describe("model procesu", () => {
  it("krok wstawiony na przejściu wchodzi pomiędzy", () => {
    const out = insertStep(SPEC, { edge: "e1", pool: "p1" }, "task", "Recenzja")!;
    expect(out.id).toBe("s2");
    expect(pairs(out.spec)).toEqual(["s1>s2:next", "s2>s9:next"]);
    expect(out.spec.steps.at(-1)).toMatchObject({ pool: "p1", kind: "task", title: "Recenzja" });
  });

  it("strzałka z kotwicy: dalej (zastępuje), do wcześniejszego kroku — powrót, z bramki — gałąź, „gdy odrzucone” — dokądkolwiek", () => {
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [step("s1", "p1", "task"), step("s2", "p1", "task"), step("g", "p1", "gate"), step("s9", "p2", "end"), step("w", "p1", "wait")],
      edges: [edge("a", "s1", "s2"), edge("b", "s2", "s9")],
    };
    // dalej: zastępuje dotychczasową drogę
    expect(pairs(connectSteps(spec, "s1", "s9")!)).toEqual(["s1>s9:next", "s2>s9:next"]);
    // do wcześniejszego kroku: powrót do poprawki (droga dalej zostaje)
    expect(pairs(connectSteps(spec, "s2", "s1")!)).toEqual(["s1>s2:next", "s2>s1:rework", "s2>s9:next"]);
    // bramka: każda strzałka to kolejna gałąź; ta sama drugi raz — bez zmian
    const gated = connectSteps(connectSteps(spec, "g", "s1")!, "g", "s9")!;
    expect(pairs(gated).filter((p) => p.startsWith("g>"))).toEqual(["g>s1:next", "g>s9:next"]);
    expect(connectSteps(gated, "g", "s9")).toBeNull();
    // „gdy odrzucone” z zadania: także do przodu; drugi raz — zastępuje
    const rejected = connectSteps(spec, "s1", "s9", "rework")!;
    expect(pairs(rejected)).toContain("s1>s9:rework");
    expect(pairs(connectSteps(rejected, "s1", "s2", "rework")!).filter((p) => p.endsWith("rework"))).toEqual(["s1>s2:rework"]);
    // bez sensu: do siebie, z końca
    expect(connectSteps(spec, "s1", "s1")).toBeNull();
    expect(connectSteps(spec, "s9", "s1")).toBeNull();
    // usunięcie strzałki
    expect(pairs(removeEdge(spec, "a"))).toEqual(["s2>s9:next"]);
  });

  it("pool nowego kroku: pool punktu, inaczej pool sąsiedniego kroku albo pierwszy; bez pooli — nie ma gdzie", () => {
    expect(insertStep(SPEC, { edge: "e1", pool: "p2" }, "task", "T")!.spec.steps.at(-1)?.pool).toBe("p2");
    expect(insertStep(SPEC, { edge: "e1" }, "task", "T")!.spec.steps.at(-1)?.pool).toBe("p1");
    expect(insertStep({ ...SPEC, pools: [] }, { edge: "e1" }, "task", "T")).toBeNull();
  });

  it("koniec tylko na końcu drogi; nad startem nowy krok staje się startem; pusty proces — pierwszy krok to start", () => {
    expect(insertStep(SPEC, { edge: "e1" }, "end", "K")).toBeNull();
    const before = insertStep(SPEC, { before: "s1", pool: "p2" }, "task", "Q")!;
    expect(before.spec.start).toBe(before.id);
    expect(pairs(before.spec)).toContain(`${before.id}>s1:next`);
    const empty = { ...SPEC, steps: [], edges: [], start: null };
    expect(insertStep(empty, { pool: "p1" }, "task", "T")!.spec.start).toBe("s1");
  });

  it("dopisanie bez miejsca — po ostatnim kroku bez drogi dalej; bramka dostaje kolejną gałąź", () => {
    const open = { ...SPEC, edges: [] };
    expect(pairs(insertStep(open, {}, "end", "K")!.spec)).toEqual(["s1>s2:next"]);
    const gated = insertStep(SPEC, { edge: "e1" }, "gate", "G")!;
    const branch = insertStep(gated.spec, { after: gated.id, pool: "p1" }, "task", "T")!;
    expect(branch.spec.edges.filter((e) => e.source === gated.id).map((e) => e.target)).toEqual(["s9", branch.id]);
  });

  it("formularz kroku zmienia treść i warunki gałęzi bramki — przejść, poola i startu nie dotyka", () => {
    const gate = step("g", "p2", "gate");
    const spec = { ...SPEC, steps: [...SPEC.steps, gate], edges: [...SPEC.edges, edge("g1", "g", "s9"), edge("g2", "g", "s1")] };
    const out = updateStep(spec, { ...gate, title: "Wdrożyć?", instructions: "Czy gotowe?" }, [" gotowe ", ""]);
    expect(out.edges.filter((e) => e.source === "g").map((e) => [e.target, e.condition])).toEqual([
      ["s9", "gotowe"],
      ["s1", ""],
    ]);
    expect(out.steps.find((s) => s.id === "g")).toMatchObject({ title: "Wdrożyć?", instructions: "Czy gotowe?", pool: "p2", kind: "gate" });
    expect(out.start).toBe("s1");
    expect(updateStep(SPEC, { ...SPEC.steps[0]!, instructions: "zrób" }).edges).toEqual(SPEC.edges);
  });

  it("usunięcie pierwszego kroku oddaje start jego jedynemu następnikowi (nie końcowi)", () => {
    expect(removeStep(SPEC, "s1").start).toBeNull();
    const chain = { ...SPEC, steps: [...SPEC.steps, step("s2", "p1", "task")], edges: [edge("e1", "s1", "s2"), edge("e2", "s2", "s9")] };
    expect(removeStep(chain, "s1").start).toBe("s2");
    expect(removeStep({ ...SPEC, steps: [...SPEC.steps, step("s2", "p1", "task")], edges: [edge("e1", "s1", "s9"), edge("e2", "s1", "s2")] }, "s1").start).toBeNull();
  });

  it("odłączenie kroku nie rwie procesu: wejścia prowadzą do jego następnika, zwroty do niego znikają", () => {
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [step("s1", "p1", "task"), step("s2", "p1", "task"), step("r", "p1", "task"), step("s9", "p2", "end")],
      edges: [edge("a", "s1", "s2"), edge("b", "s2", "r"), edge("c", "r", "s9"), edge("d", "r", "s2", "rework")],
    };
    const out = detachStep(spec, "s2");
    expect(pairs(out)).toEqual(["r>s9:next", "s1>r:next"]);
    expect(detachStep(spec, "s1").start).toBe("s2");
  });

  it("przeniesienie kroku zachowuje id i treść; miejsca obok siebie nie przenosi", () => {
    const spec: ProcessSpec = { ...SPEC, steps: [...SPEC.steps, { ...step("s2", "p1", "task"), instructions: "zrób" }], edges: [edge("e1", "s1", "s2"), edge("e2", "s2", "s9")] };
    const moved = moveStep(spec, "s2", { before: "s1" })!;
    expect(moved.start).toBe("s2");
    expect(pairs(moved)).toEqual(["s1>s9:next", "s2>s1:next"]);
    expect(moved.steps.find((s) => s.id === "s2")?.instructions).toBe("zrób");
    expect(moveStep(spec, "s2", { edge: "e1" })).toBeNull();
    expect(moveStep(spec, "s2", { edge: "e2" })).toBeNull();
  });

  it("bramka przenosi się razem z gałęziami — zmienia się tylko to, co do niej prowadzi", () => {
    // s1 → g → (s9 „tak”, s3 → s2); s2 bez drogi dalej
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [step("s1", "p1", "task"), step("s2", "p1", "task"), step("g", "p2", "gate"), step("s3", "p1", "task"), step("s9", "p2", "end")],
      edges: [edge("a", "s1", "g"), edge("b", "g", "s9", "next", "tak"), edge("c", "g", "s3"), edge("d", "s3", "s2")],
    };
    const under = moveStep(spec, "g", { after: "s2", pool: "p2" })!;
    expect(pairs(under)).toEqual(["g>s3:next", "g>s9:next", "s2>g:next", "s3>s2:next"]);
    expect(under.edges.find((e) => e.source === "g" && e.target === "s9")?.condition).toBe("tak");
    // na przejściu A→B: A prowadzi do bramki, B jest kolejną gałęzią
    const between = moveStep(spec, "g", { edge: "d" })!;
    expect(pairs(between)).toEqual(["g>s2:next", "g>s3:next", "g>s9:next", "s3>g:next"]);
    // nad startem: bramka zostaje startem, dotychczasowy start — jej gałęzią
    const first = moveStep(spec, "g", { before: "s1" })!;
    expect(first.start).toBe("g");
    expect(pairs(first)).toEqual(["g>s1:next", "g>s3:next", "g>s9:next", "s3>s2:next"]);
    // na własnej gałęzi — bez zmian
    expect(moveStep(spec, "g", { edge: "b" })).toBeNull();
    expect(moveStep(spec, "g", { after: "g" })).toBeNull();
  });

  it("usunięcie poola usuwa jego kroki, przejścia i start", () => {
    const out = removePool(SPEC, "p1");
    expect(out.pools.map((p) => p.id)).toEqual(["p2"]);
    expect(out.steps.map((s) => s.id)).toEqual(["s9"]);
    expect(out.edges).toEqual([]);
    expect(out.start).toBeNull();
  });
});

const PIPELINE: ProcessSpec = {
  name: "Wytwarzanie",
  description: "",
  pools: [
    { id: "ba", name: "", agent_id: "a1" },
    { id: "dev", name: "", agent_id: "a2" },
    { id: "me", name: "", agent_id: "a4" },
    { id: "empty", name: "", agent_id: "a3" },
  ],
  steps: [step("an", "ba", "task"), step("code", "dev", "task"), step("rev", "dev", "task"), { ...step("ask", "me", "task"), ask_human: true, approval: true }, step("gate", "me", "gate"), step("fix", "dev", "task"), step("end", "me", "end")],
  edges: [
    edge("e1", "an", "code"),
    edge("e2", "code", "rev"),
    edge("e3", "rev", "ask"),
    edge("e4", "rev", "code", "rework"),
    edge("e5", "ask", "gate"),
    edge("e6", "gate", "end", "next", "zgoda"),
    edge("e7", "gate", "fix"),
    edge("e8", "fix", "end"),
  ],
  start: "an",
};

describe("układ kanwy", () => {
  it("poole w kolejności definicji (także pusty), kroki w dół wg rangi, gałęzie bramki na osobnych torach", () => {
    const l = computeLayout(PIPELINE);
    expect(l.pools.map((p) => p.id)).toEqual(["ba", "dev", "me", "empty"]);
    const rank = (id: string) => l.steps.get(id)!.rank;
    expect(["an", "code", "rev", "ask", "gate"].map(rank)).toEqual([0, 1, 2, 3, 4]);
    expect(rank("end")).toBe(6); // po „fix” (ranga 5)
    const rects = [...l.steps.values()].map((s) => s.rect);
    rects.forEach((a, i) => rects.slice(i + 1).forEach((b) => expect(overlaps(a, b, 8)).toBe(false)));
    expect(computeLayout(PIPELINE)).toEqual(l); // deterministyczny
  });

  it("zwinięty pool: wąski pasek, przewody do jego kroków wchodzą w pasek, wewnętrzne widoczne, bez „+” w środku", () => {
    const open = computeLayout(PIPELINE);
    const l = computeLayout(PIPELINE, new Set(["dev"]));
    const dev = l.pools.find((p) => p.id === "dev")!;
    expect(dev.folded).toBe(true);
    expect(dev.rect.w).toBe(LAYOUT.foldedW);
    expect(dev.stepIds).toEqual(["code", "rev", "fix"]);
    // kolejne poole przesuwają się w lewo o oszczędzoną szerokość
    const saved = open.pools.find((p) => p.id === "dev")!.rect.w - LAYOUT.foldedW;
    expect(l.pools.find((p) => p.id === "me")!.rect.x).toBe(open.pools.find((p) => p.id === "me")!.rect.x - saved);
    // kroki zwiniętego poola leżą w pasku
    for (const id of ["code", "rev", "fix"]) {
      const r = l.steps.get(id)!.rect;
      expect(r.x).toBeGreaterThanOrEqual(dev.rect.x);
      expect(r.x + r.w).toBeLessThanOrEqual(dev.rect.x + dev.rect.w);
    }
    const ids = l.routes.map((r) => r.id);
    expect(ids).toEqual(expect.arrayContaining(["e1", "e3", "e7", "e8"])); // wejścia i wyjścia z paska
    expect(ids).toEqual(expect.arrayContaining(["e2", "e4"])); // przewody wewnątrz paska też są widoczne
    const keys = l.points.map((p) => p.key);
    expect(keys).not.toContain("edge:e1");
    expect(keys.some((k) => k.startsWith("lane:") && k.endsWith(":dev"))).toBe(false);
    expect(keys.some((k) => k.startsWith("lane:code") || k.startsWith("lane:rev"))).toBe(false);
  });

  it("zwrot do poprawki to trasa powrotna; „+” na przejściach, pod bramką, nad startem i w pustym poolu", () => {
    const l = computeLayout(PIPELINE);
    expect(l.routes.find((r) => r.id === "e4")?.back).toBe(true);
    expect(l.routes.filter((r) => r.back).map((r) => r.id)).toEqual(["e4"]);
    const keys = l.points.map((p) => p.key);
    expect(keys).toEqual(expect.arrayContaining(["edge:e1", "edge:e2", "after:gate", "before:an", "pool:empty"]));
    expect(keys).not.toContain("edge:e4");
    expect(keys.filter((k) => k.startsWith("after:"))).toEqual(["after:gate"]);
  });

  it("zmiana toru: punkt „lane” przy kroku w innych poolach agentów, przeniesienie zachowuje przejścia", () => {
    const spec: ProcessSpec = { ...SPEC, steps: [step("s1", "p1", "task"), step("s2", "p1", "task"), step("s9", "p2", "end")], edges: [edge("e1", "s1", "s2"), edge("e2", "s2", "s9")] };
    const keys = computeLayout(spec).points.map((p) => p.key);
    expect(keys).toContain("lane:s2:p2");
    expect(keys).not.toContain("lane:s2:p1");
    const moved = moveToPool(spec, "s2", "p2");
    expect(moved?.steps.find((s) => s.id === "s2")?.pool).toBe("p2");
    expect(pairs(moved as ProcessSpec)).toEqual(pairs(spec));
    expect(moveToPool(spec, "s2", "p1")).toBeNull();
  });

  it("zadanie manualne można przenieść do toru agenta (asystent), oczekiwania nie", () => {
    const spec: ProcessSpec = { ...SPEC, pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true }], steps: [step("s1", "p1", "task"), step("m", "system", "manual"), step("s9", "p2", "end")], edges: [edge("e1", "s1", "m"), edge("e2", "m", "s9")] };
    expect(computeLayout(spec).points.some((p) => p.key.startsWith("lane:m:p1"))).toBe(true);
    expect(moveToPool(spec, "m", "p1")?.steps.find((s) => s.id === "m")?.pool).toBe("p1");
    const waiting: ProcessSpec = { ...spec, steps: spec.steps.map((s) => (s.id === "m" ? { ...s, kind: "wait" } : s)) };
    expect(computeLayout(waiting).points.some((p) => p.key.startsWith("lane:m:"))).toBe(false);
    expect(moveToPool(waiting, "m", "p1")).toBeNull();
  });
});

describe("odstępy przewodów", () => {
  /** Bramka `g` z `n` gałęziami do kroków w jednym rzędzie (dwa poole), każda gałąź scala się w końcu. */
  const fan = (n: number): ProcessSpec => {
    const branches = Array.from({ length: n }, (_, i) => step(`b${i}`, i % 2 ? "p2" : "p1", "task"));
    return {
      ...SPEC,
      steps: [step("s1", "p1", "task"), step("g", "p1", "gate"), ...branches, step("s9", "p1", "end")],
      edges: [edge("e0", "s1", "g"), ...branches.map((b, i) => edge(`g${i}`, "g", b.id)), ...branches.map((b, i) => edge(`m${i}`, b.id, "s9"))],
    };
  };
  const start = (path: string) => path.match(/^M ([-\d.]+) ([-\d.]+)/)!.slice(1).map(Number) as [number, number];
  /** y poziomego odcinka w szczelinie = y punktu kontrolnego pierwszego zagięcia (trasa: port, w dół, w bok, w dół) */
  const laneY = (path: string) => Number(path.match(/Q [-\d.]+ ([-\d.]+)/)?.[1] ?? NaN);

  it.each([3, 5])("bramka z %i gałęziami: porty co najmniej 24 px, odcinki w szczelinie co najmniej laneStep", (n) => {
    const l = computeLayout(fan(n));
    const out = l.routes.filter((r) => /^g\d/.test(r.id));
    const xs = out.map((r) => start(r.path)[0]).sort((a, b) => a - b);
    for (let i = 1; i < xs.length; i += 1) expect((xs[i] as number) - (xs[i - 1] as number)).toBeGreaterThanOrEqual(24);
    const ys = out.map((r) => laneY(r.path)).filter((y) => !Number.isNaN(y)).sort((a, b) => a - b);
    expect(ys.length).toBeGreaterThanOrEqual(n - 1);
    for (let i = 1; i < ys.length; i += 1) expect((ys[i] as number) - (ys[i - 1] as number)).toBeGreaterThanOrEqual(LAYOUT.laneStep);
    // odcinki mieszczą się w szczelinie: między dołem bramki a górą gałęzi
    const gate = l.steps.get("g")!.rect;
    const row = l.steps.get("b0")!.rect;
    for (const y of ys) {
      expect(y).toBeGreaterThan(gate.y + gate.h + 10);
      expect(y).toBeLessThan(row.y - 10);
    }
  });

  it("szczelina rośnie z liczbą odcinków, rzędy się nie nakładają, układ deterministyczny", () => {
    expect(gapHeight(1)).toBe(LAYOUT.rowGap);
    expect(gapHeight(7)).toBeGreaterThan(gapHeight(3));
    const spec = fan(5);
    const a = computeLayout(spec);
    const b = computeLayout(spec);
    expect(a.routes).toEqual(b.routes);
    const rects = [...a.steps.values()].map((p) => p.rect);
    for (let i = 0; i < rects.length; i += 1) for (let j = i + 1; j < rects.length; j += 1) expect(overlaps(rects[i]!, rects[j]!, 8)).toBe(false);
    // szczelina pod bramką z pięcioma gałęziami jest wyższa niż pod krokiem z jednym przejściem
    const top = (id: string) => a.steps.get(id)!.rect.y;
    expect(top("b0") - top("g")).toBeGreaterThan(top("g") - top("s1"));
  });

  it("proces liniowy zachowuje dotychczasowe odstępy rzędów", () => {
    const l = computeLayout({ ...SPEC, steps: [step("s1", "p1", "task"), step("s2", "p1", "task"), step("s9", "p1", "end")], edges: [edge("a", "s1", "s2"), edge("b", "s2", "s9")] });
    const top = (id: string) => l.steps.get(id)!.rect.y;
    expect(top("s2") - top("s1")).toBe(LAYOUT.nodeH + LAYOUT.rowGap);
    expect(top("s9") - top("s2")).toBe(LAYOUT.nodeH + LAYOUT.rowGap);
  });
});

describe("Uruchom proces: agent startowy i tor", () => {
  it("firstAgent: pierwszy osiągalny krok z agentem, pomija krok systemowy na starcie", async () => {
    const { firstAgent } = await import("../subprocessStart");
    const detail = {
      pools: [{ id: "a", name: "", agent_id: "ag1", agent_name: "Księgowa", avatar: null, missing: false }],
      spec: {
        name: "Pod",
        description: "",
        pools: [{ id: "a", name: "", agent_id: "ag1" }, { id: "system", name: "", agent_id: null, system: true }],
        steps: [step("czekaj", "system", "wait"), step("licz", "a", "task"), step("end", "a", "end")],
        edges: [edge("e1", "czekaj", "licz"), edge("e2", "licz", "end")],
        start: "czekaj",
      },
    } as unknown as Parameters<typeof firstAgent>[0];
    expect(firstAgent(detail)).toEqual({ id: "ag1", name: "Księgowa", avatar: null });
  });

  it("krok „Uruchom proces” można przenieść do toru agenta i z powrotem, pusty pool systemowy znika", () => {
    const spec: ProcessSpec = {
      ...SPEC,
      pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true }],
      steps: [...SPEC.steps, step("sub", "system", "subprocess")],
    };
    const moved = moveToPool(spec, "sub", "p1")!;
    expect(moved.steps.find((s) => s.id === "sub")?.pool).toBe("p1");
    expect(moved.pools.some((p) => p.system)).toBe(false);
    expect(moveToPool({ ...spec, steps: [...SPEC.steps, step("w", "system", "wait")] }, "w", "p1")).toBeNull();
  });
});

describe("grupowanie jednakowych akcji na schemacie", () => {
  it("3 zapisy pod rząd w jednym torze to jedna grupa, przewody wychodzą z bloczka grupy", async () => {
    const { collapseGroups, collapsedOf, findGroups } = await import("../grouping");
    const spec: ProcessSpec = {
      name: "G",
      description: "",
      pools: [{ id: "p1", name: "", agent_id: "a1" }, { id: "system", name: "", agent_id: null, system: true }],
      steps: [step("t", "p1", "task"), step("z1", "system", "object_save"), step("z2", "system", "object_save"), step("z3", "system", "object_save"), step("end", "p1", "end")],
      edges: [edge("e1", "t", "z1"), edge("e2", "z1", "z2"), edge("e3", "z2", "z3"), edge("e4", "z3", "end")],
      start: "t",
    };
    const groups = findGroups(spec);
    expect(groups).toEqual([{ id: "z1", ids: ["z1", "z2", "z3"], kind: "object_save" }]);
    const view = collapseGroups(spec, groups);
    expect(view.steps.map((s) => s.id)).toEqual(["t", "z1", "end"]);
    expect(view.edges.map((e) => `${e.source}>${e.target}`)).toEqual(["t>z1", "z1>end"]);
    expect(computeLayout(view).steps.has("z2")).toBe(false);
    // ręczny wybór ma pierwszeństwo przed powiększeniem
    expect(collapsedOf(groups, {}, false)).toHaveLength(1);
    expect(collapsedOf(groups, {}, true)).toHaveLength(0);
    expect(collapsedOf(groups, { z1: "closed" }, true)).toHaveLength(1);
    expect(collapsedOf(groups, { z1: "open" }, false)).toHaveLength(0);
  });

  it("rozgałęzienie, inny tor, zadania agenta i ścieżka błędu przerywają grupę", async () => {
    const { findGroups } = await import("../grouping");
    const base: ProcessSpec = {
      name: "G",
      description: "",
      pools: [{ id: "p1", name: "", agent_id: "a1" }, { id: "system", name: "", agent_id: null, system: true }],
      steps: [step("z1", "system", "object_save"), step("z2", "system", "object_save"), step("t1", "p1", "task"), step("t2", "p1", "task"), step("end", "p1", "end")],
      edges: [edge("e1", "z1", "z2"), edge("e2", "z2", "t1"), edge("e3", "t1", "t2"), edge("e4", "t2", "end")],
      start: "z1",
    };
    expect(findGroups(base).map((g) => g.ids)).toEqual([["z1", "z2"]]);
    const withError = { ...base, edges: [...base.edges, { ...edge("e5", "z1", "end"), kind: "error" as const }] } as ProcessSpec;
    expect(findGroups(withError)).toEqual([]);
  });
});

describe("bramka w ścieżce systemowej", () => {
  it("zostaje w ścieżce systemowej, gdy proces nie ma agentów", async () => {
    const { poolFor, SYSTEM_POOL } = await import("../processApi");
    const spec = { pools: [], steps: [], edges: [] } as never;
    expect(poolFor(spec, {} as never, "gate")).toBe(SYSTEM_POOL);
    expect(poolFor(spec, { pool: SYSTEM_POOL } as never, "gate")).toBe(SYSTEM_POOL);
  });
});
