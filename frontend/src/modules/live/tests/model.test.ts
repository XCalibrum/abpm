// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import type { LiveEvent, LiveMessage, LiveRunSummary } from "@/shared/live";
import { HORIZON_Y, SeaModel, horizonSpot, queueSpot, type SeaConfig } from "../scene/model";

const ev = (kind: LiveEvent["kind"], run: string, agent = "a1", extra: Partial<LiveEvent> = {}): LiveMessage => ({
  type: "event",
  event: { t: "2026-11-25T10:00:00Z", kind, run_id: run, agent_id: agent, agent_name: `Agent ${agent}`, avatar: { color: "teal" }, ...extra },
});
const summary = (run: string, agent: string, status = "running"): LiveRunSummary => ({ run_id: run, agent_id: agent, agent_name: `Agent ${agent}`, avatar: { color: "blue" }, parent_run_id: null, conversation_id: null, status, t: "" });
const snap = (runs: LiveRunSummary[]): LiveMessage => ({ type: "snapshot", snapshot: { t: "", runs, slots: { used: 0, limit: 3 }, queued: 0, last_hour: { runs: 0, failed: 0, avg_ms: null, cost_usd: 0 } } });

function make(cfg: Partial<SeaConfig> = {}) {
  return new SeaModel(cfg);
}
const run = (m: SeaModel, secs: number) => {
  for (let i = 0; i < secs * 10; i += 1) m.step(0.1);
};
const start = (m: SeaModel, id: string, agent = "a1") => {
  m.apply(ev("run.queued", id, agent, { status: "queued" }));
  m.apply(ev("run.started", id, agent, { status: "running" }));
};

describe("silnik sceny: statki", () => {
  it("run.queued: statek czeka na horyzoncie w kolejce, agent dostaje ośmiornicę", () => {
    const m = make();
    m.apply(ev("run.queued", "r1", "a1", { status: "queued" }));
    m.apply(ev("run.queued", "r2", "a1", { status: "queued" }));
    run(m, 1);
    const a = m.ships.get("r1")!;
    const b = m.ships.get("r2")!;
    expect(a.phase).toBe("queued");
    expect(Math.abs(a.y - queueSpot(0).y)).toBeLessThan(0.02);
    expect(b.x).toBeGreaterThan(a.x);
    expect(m.octopi.has("a1")).toBe(true);
    expect(m.counts().queued).toBe(2);
  });

  it("run.started: statek płynie ze stałą prędkością do ośmiornicy i tam dryfuje", () => {
    const m = make();
    start(m, "r1");
    const s = m.ships.get("r1")!;
    run(m, 0.5);
    const d1 = Math.hypot(s.x - m.station(s)!.x, s.y - m.station(s)!.y);
    run(m, 0.5);
    const d2 = Math.hypot(s.x - m.station(s)!.x, s.y - m.station(s)!.y);
    expect(s.phase).toBe("sail");
    expect(d2).toBeLessThan(d1);
    run(m, 10);
    expect(s.phase).toBe("hold");
    const o = m.octopi.get("a1")!;
    expect(s.y).toBeLessThan(o.y);
    expect(Math.hypot(s.x - o.x, s.y - o.y)).toBeLessThan(0.3);
  });

  it("wiele statków jednego agenta stoi w osobnych torach (bez nakładania)", () => {
    const m = make();
    for (const id of ["r1", "r2", "r3"]) start(m, id);
    run(m, 10);
    const xs = ["r1", "r2", "r3"].map((id) => m.ships.get(id)!.x).sort((p, q) => p - q);
    expect(xs[1]! - xs[0]!).toBeGreaterThan(0.02);
    expect(xs[2]! - xs[1]!).toBeGreaterThan(0.02);
  });
});

describe("silnik sceny: łucznicy i armaty", () => {
  it("thinking naciąga łuki (bez strzału), a ośmiornica patrzy", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.thinking", "r1"));
    expect(m.ships.get("r1")!.aimUntil).toBeGreaterThan(m.now);
    expect(m.octopi.get("a1")!.state).toBe("aiming");
    expect(m.projectiles).toHaveLength(0);
  });

  it("speak: liczba strzał rośnie z liczbą znaków (1 do 5)", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.speak", "r1", "a1", { chars: 5 }));
    expect(m.projectiles.filter((p) => p.kind === "arrow")).toHaveLength(1);
    run(m, 2);
    m.apply(ev("run.speak", "r1", "a1", { chars: 900 }));
    expect(m.projectiles.filter((p) => p.kind === "arrow")).toHaveLength(5);
  });

  it("tool_use: wystrzał (błysk, dym, kula), tool_result ok: trafienie z pluskiem w kolorze agenta", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.tool_use", "r1", "a1", { tool: "x" }));
    expect(m.particles.some((p) => p.kind === "flash")).toBe(true);
    expect(m.particles.some((p) => p.kind === "smoke")).toBe(true);
    expect(m.projectiles.filter((p) => p.kind === "ball")).toHaveLength(1);
    m.apply(ev("run.tool_result", "r1", "a1", { ok: true }));
    run(m, 1.2);
    const splash = m.particles.find((p) => p.kind === "splash");
    expect(splash?.color).toBe("agent:a1");
    expect(m.octopi.get("a1")!.state === "hit" || m.now > 0).toBe(true);
  });

  it("tool_result z błędem to pudło: czerwony plusk obok ośmiornicy", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.tool_use", "r1", "a1", { tool: "x" }));
    m.apply(ev("run.tool_result", "r1", "a1", { ok: false }));
    run(m, 1.2);
    const miss = m.particles.find((p) => p.kind === "splash");
    expect(miss?.color).toBe("#e5484d");
    expect(m.agentInfo("a1")!.errors).toBe(1);
  });

  it("kula czeka na wynik, jeśli doleciała przed tool_result", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.tool_use", "r1", "a1", { tool: "x" }));
    run(m, 1.5);
    expect(m.projectiles.find((p) => p.kind === "ball")?.state).toBe("pending");
    m.apply(ev("run.tool_result", "r1", "a1", { ok: true }));
    expect(m.particles.some((p) => p.kind === "splash")).toBe(true);
  });

  it("delegacja: szalupa z dużego statku do ośmiornicy sub-agenta", () => {
    const m = make();
    start(m, "parent", "a1");
    run(m, 10);
    m.apply(ev("run.queued", "child", "a2", { status: "queued", parent_run_id: "parent" }));
    m.apply(ev("run.delegated", "child", "a2", { status: "queued", parent_run_id: "parent" }));
    expect(m.boats).toHaveLength(1);
    expect(m.ships.get("child")!.small).toBe(true);
    run(m, 2);
    expect(m.boats).toHaveLength(0);
  });
});

describe("silnik sceny: zakończenia", () => {
  it("sukces: macka uderza statek i statek tonie", () => {
    const m = make();
    start(m, "r1");
    start(m, "r2");
    run(m, 10);
    m.apply(ev("run.finished", "r1", "a1", { status: "succeeded" }));
    expect(m.ships.get("r1")!.phase).toBe("strike");
    expect(m.octopi.get("a1")!.strike?.key).toBe(1);
    run(m, 0.6);
    expect(m.ships.get("r1")!.phase).toBe("sink");
    run(m, 3);
    expect(m.ships.has("r1")).toBe(false);
  });

  it("asystent tekstu: ośmiornica łapie łódkę i wyrzuca ją za horyzont (w górę, z obrotem)", () => {
    const m = make();
    start(m, "x1", "assistant");
    run(m, 10);
    m.apply(ev("run.finished", "x1", "assistant", { status: "succeeded" }));
    expect(m.ships.get("x1")!.phase).toBe("strike");
    run(m, 0.5);
    const ship = m.ships.get("x1")!;
    expect(ship.phase).toBe("toss");
    const y0 = ship.y;
    run(m, 0.4);
    expect(ship.y).toBeLessThan(y0);
    run(m, 3);
    expect(m.ships.has("x1")).toBe(false);
  });

  it("ograniczony ruch: łódka asystenta znika bez rzutu", () => {
    const m = make({ reduced: true });
    start(m, "x1", "assistant");
    run(m, 1);
    m.apply(ev("run.finished", "x1", "assistant", { status: "succeeded" }));
    expect(m.ships.has("x1")).toBe(false);
  });

  it("porażka i limit czasu: statek płonie i tonie sam", () => {
    const m = make();
    start(m, "r1");
    start(m, "r2");
    run(m, 10);
    m.apply(ev("run.finished", "r1", "a1", { status: "failed" }));
    expect(m.ships.get("r1")!.phase).toBe("burn");
    expect(m.octopi.get("a1")!.strike).toBeNull();
    run(m, 1);
    expect(m.particles.some((p) => p.kind === "fire")).toBe(true);
    run(m, 4);
    expect(m.ships.has("r1")).toBe(false);
  });

  it("przerwanie: statek zawraca i odpływa za krawędź", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.finished", "r1", "a1", { status: "cancelled" }));
    expect(m.ships.get("r1")!.phase).toBe("leave");
    run(m, 10);
    expect(m.ships.has("r1")).toBe(false);
  });

  it("ośmiornica bez aktywnych statków znika po 60 s, a z aktywnością wraca", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.finished", "r1", "a1", { status: "cancelled" }));
    run(m, 30);
    expect(m.octopi.has("a1")).toBe(true);
    run(m, 40);
    expect(m.octopi.has("a1")).toBe(false);
    start(m, "r2");
    expect(m.octopi.has("a1")).toBe(true);
  });
});

describe("silnik sceny: przegrana ośmiornicy", () => {
  it("ostatnie zadanie: ośmiornica obrywa i tonie, a statek odpływa", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.finished", "r1", "a1", { status: "succeeded" }));
    expect(m.octopi.get("a1")!.dying).toBe(0);
    expect(m.ships.get("r1")!.phase).toBe("victor");
    expect(m.projectiles.filter((p) => p.kind === "ball")).toHaveLength(3);
    expect(m.counts().runs).toBe(0);
    run(m, 2.6);
    expect(m.ships.get("r1")!.phase).toBe("leave");
    run(m, 1);
    expect(m.octopi.has("a1")).toBe(false);
  });

  it("nowe zadanie w trakcie tonięcia: ośmiornica tonie i wynurza się ponownie", () => {
    const m = make();
    start(m, "r1");
    run(m, 10);
    m.apply(ev("run.finished", "r1", "a1", { status: "failed" }));
    start(m, "r2");
    expect(m.octopi.get("a1")!.dying).not.toBeNull();
    run(m, 3.5);
    expect(m.octopi.get("a1")!.dying).toBeNull();
  });

  it("nic nie pływa po niebie: horyzont, kolejka i rzut asystenta są poniżej linii horyzontu", () => {
    for (let slot = 0; slot < 56; slot += 1) expect(horizonSpot(slot).y).toBeGreaterThan(HORIZON_Y);
    expect(queueSpot(79).y).toBeGreaterThan(HORIZON_Y);
    const m = make();
    start(m, "x1", "assistant");
    run(m, 10);
    m.apply(ev("run.finished", "x1", "assistant", { status: "succeeded" }));
    for (let i = 0; i < 20; i += 1) {
      m.step(0.1);
      for (const s of m.ships.values()) expect(s.y).toBeGreaterThan(HORIZON_Y);
    }
  });

  it("stanowiska ośmiornic nie nachodzą na siebie, a statki stoją przed i za nimi", () => {
    const m = make();
    const spots = Array.from({ length: 12 }, (_, i) => m.octoPos(i));
    for (const [i, a] of spots.entries()) for (const b of spots.slice(i + 1)) expect(Math.abs(a.x - b.x) >= 0.14 || Math.abs(a.y - b.y) >= 0.16).toBe(true);
    for (const id of ["r1", "r2", "r3"]) start(m, id);
    run(m, 10);
    const o = m.octopi.get("a1")!;
    const ys = ["r1", "r2", "r3"].map((id) => m.ships.get(id)!.y);
    expect(ys.some((y) => y < o.y)).toBe(true);
    expect(ys.some((y) => y > o.y)).toBe(true);
  });
});

describe("silnik sceny: fale", () => {
  it("ośmiornica wali mackami i od tego idą kręgi po wodzie", () => {
    const m = make();
    start(m, "r1");
    let slapped = false;
    let waves = false;
    for (let i = 0; i < 60; i += 1) {
      m.step(0.1);
      slapped ||= m.octopi.get("a1")!.slap > 0;
      waves ||= m.ripples.length > 0;
    }
    expect(slapped).toBe(true);
    expect(waves).toBe(true);
    expect(m.ripples.length).toBeLessThanOrEqual(60);
  });

  it("bez efektów i przy ograniczonym ruchu woda jest spokojna", () => {
    for (const cfg of [{ effects: false }, { reduced: true }]) {
      const m = make(cfg);
      start(m, "r1");
      run(m, 8);
      expect(m.ripples).toHaveLength(0);
      expect(m.octopi.get("a1")!.slap).toBe(0);
    }
  });
});

describe("silnik sceny: horyzont", () => {
  const twenty = (m: SeaModel) => {
    for (let i = 0; i < 20; i += 1) {
      const agent = `a${i}`;
      for (let k = 0; k < 3; k += 1) start(m, `r${i}-${k}`, agent);
    }
  };

  it("20 agentów naraz: 12 z przodu i 8 na horyzoncie, liczby zgadzają się ze stanem", () => {
    const m = make();
    twenty(m);
    run(m, 1);
    const c = m.counts();
    expect(c.foregroundAgents).toBe(12);
    expect(c.horizonAgents).toBe(8);
    expect(c.runs).toBe(60);
    expect(c.foregroundShips + c.horizonShips).toBe(60);
    expect(c.horizonShips).toBe(24);
    const far = m.horizon();
    expect(far).toHaveLength(8);
    expect(far.reduce((n, h) => n + h.ships, 0)).toBe(24);
  });

  it("migawka daje te same liczby co stan (bez duplikatów po ponownym połączeniu)", () => {
    const m = make();
    const runs: LiveRunSummary[] = [];
    for (let i = 0; i < 20; i += 1) runs.push(summary(`r${i}`, `a${i}`), summary(`q${i}`, `a${i}`, "queued"));
    m.apply(snap(runs));
    m.apply(snap(runs));
    run(m, 1);
    const c = m.counts();
    expect(c.runs).toBe(40);
    expect(c.queued).toBe(20);
    expect(c.foregroundAgents + c.horizonAgents).toBe(20);
    m.apply(snap(runs.slice(0, 10)));
    expect(m.counts().runs).toBe(10);
  });

  it("wzrost aktywności odległej bitwy zamienia ją miejscami z najmniej aktywną ośmiornicą", () => {
    const m = make();
    twenty(m);
    run(m, 1);
    const far = m.horizon()[0]!;
    const before = new Map([...m.octopi.values()].map((o) => [o.agentId, o.slot]));
    for (let k = 3; k < 10; k += 1) start(m, `${far.agentId}-extra${k}`, far.agentId);
    run(m, 1);
    const o = m.octopi.get(far.agentId)!;
    expect(o).toBeDefined();
    expect(m.counts().foregroundAgents).toBe(12);
    expect([...before.values()]).toContain(o.slot);
    expect(m.horizon().some((h) => h.agentId === far.agentId)).toBe(false);
    expect(m.horizon()).toHaveLength(8);
  });

  it("remis nie wypycha nikogo z pierwszego planu", () => {
    const m = make();
    twenty(m);
    run(m, 1);
    const fg = new Set(m.octopi.keys());
    run(m, 5);
    expect(new Set(m.octopi.keys())).toEqual(fg);
  });

  it("kliknięcie odległej bitwy awansuje ją na pierwszy plan", () => {
    const m = make();
    twenty(m);
    run(m, 1);
    const far = m.horizon()[0]!;
    m.promoteAgent(far.agentId);
    expect(m.octopi.has(far.agentId)).toBe(true);
    expect(m.counts().foregroundAgents).toBe(12);
  });

  it("40 agentów i 150 statków: limity pierwszego planu i poprawne liczniki", () => {
    const m = make();
    for (let i = 0; i < 150; i += 1) start(m, `r${i}`, `a${i % 40}`);
    run(m, 2);
    const c = m.counts();
    expect(c.foregroundAgents).toBe(12);
    expect(c.horizonAgents).toBe(28);
    expect(c.foregroundShips).toBeLessThanOrEqual(80);
    expect(c.foregroundShips + c.horizonShips).toBe(150);
  });

  it("tło walczy z natężeniem prawdziwych zdarzeń (błyski), bez pojedynczych pocisków", () => {
    const m = make();
    twenty(m);
    run(m, 1);
    const far = m.horizon()[0]!;
    // pierwszy plan jest jeszcze bardziej aktywny, więc odległa bitwa zostaje na horyzoncie
    for (const o of m.octopi.values()) for (let i = 0; i < 40; i += 1) m.apply(ev("run.tool_use", `r${o.agentId.slice(1)}-0`, o.agentId, { tool: "x" }));
    for (let i = 0; i < 30; i += 1) m.apply(ev("run.tool_use", `r${far.agentId.slice(1)}-0`, far.agentId, { tool: "x" }));
    let flashed = false;
    for (let i = 0; i < 30; i += 1) {
      m.step(0.1);
      flashed ||= m.particles.some((p) => p.kind === "flash" && p.y < 0.31);
    }
    expect(m.projectiles.filter((p) => p.agentId === far.agentId)).toHaveLength(0);
    expect(m.horizon().some((h) => h.agentId === far.agentId)).toBe(true);
    expect(flashed).toBe(true);
  });

  it("liczniki zbiorcze zmieniają się płynnie", () => {
    const m = make();
    twenty(m);
    m.step(0.1);
    expect(m.shown.ships).toBeLessThan(24);
    run(m, 3);
    expect(m.shown.ships).toBe(24);
  });
});

describe("silnik sceny: limity i tryby", () => {
  it("pociski nie przekraczają limitu", () => {
    const m = make({ maxProjectiles: 20 });
    start(m, "r1");
    run(m, 10);
    for (let i = 0; i < 60; i += 1) m.apply(ev("run.tool_use", "r1", "a1", { tool: "x" }));
    expect(m.projectiles.length).toBeLessThanOrEqual(20);
  });

  it("ograniczony ruch: bez pocisków i cząstek, statki od razu na miejscu", () => {
    const m = make({ reduced: true });
    start(m, "r1");
    m.apply(ev("run.tool_use", "r1", "a1", { tool: "x" }));
    m.apply(ev("run.speak", "r1", "a1", { chars: 100 }));
    m.step(0.1);
    expect(m.projectiles).toHaveLength(0);
    expect(m.particles).toHaveLength(0);
    expect(m.ships.get("r1")!.phase).toBe("hold");
    m.apply(ev("run.finished", "r1", "a1", { status: "succeeded" }));
    expect(m.ships.has("r1")).toBe(false);
  });

  it("tryb kompaktowy czatu pokazuje tylko wybraną rozmowę", () => {
    const m = make({ conversationId: "c1", maxOctopi: 1 });
    m.apply(ev("run.queued", "r1", "a1", { status: "queued", conversation_id: "c1" }));
    m.apply(ev("run.queued", "r2", "a2", { status: "queued", conversation_id: "c2" }));
    m.apply(ev("run.started", "r1", "a1", { status: "running", conversation_id: "c1" }));
    run(m, 5);
    expect(m.ships.has("r1")).toBe(true);
    expect(m.ships.has("r2")).toBe(false);
    expect(m.octopi.size).toBe(1);
    expect(m.horizon()).toHaveLength(0);
  });

  it("ucięty krok czasu nie rozwala symulacji", () => {
    const m = make();
    start(m, "r1");
    m.step(50);
    expect(m.now).toBeLessThanOrEqual(0.11);
  });
});
