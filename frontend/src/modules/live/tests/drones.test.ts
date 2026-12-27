// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import type { LiveEvent, LiveRunSummary } from "@/shared/live";
import { SeaModel } from "../scene/model";

const run: LiveRunSummary = { t: "", run_id: "r1", agent_id: "a", agent_name: "Analityk", avatar: { color: "teal" }, status: "running", parent_run_id: null, conversation_id: null };
const event = (kind: LiveEvent["kind"], extra: Partial<LiveEvent> = {}) => ({ type: "event" as const, event: { kind, run_id: "r1", agent_id: "a", ...extra } as LiveEvent });

function battle() {
  const model = new SeaModel({ look: "drones" });
  model.apply({ type: "snapshot", snapshot: { t: "", runs: [run, { ...run, run_id: "r2" }], slots: { used: 2, limit: 8 }, queued: 0, last_hour: { runs: 0, failed: 0, avg_ms: 0, cost_usd: 0 } } });
  return { model, ship: model.ships.get("r1")!, tower: model.octopi.get("a")! };
}

describe("Zatoka w stylu drony", () => {
  it("drony wiszą nad wieżą, a narzędzie to pocisk z wieży śledzący drona", () => {
    const { model, ship, tower } = battle();
    expect(ship.y).toBeLessThan(tower.y);

    model.apply(event("run.tool_use"));
    const missile = model.projectiles[0]!;
    expect(missile.homing).toBe(true);
    expect(missile.sx).toBe(tower.x);
    expect(tower.aim).toBeDefined();

    ship.x += 0.1;
    model.step(0.05);
    expect(missile.ex).toBeCloseTo(model.ships.get("r1")!.x, 5);

    // trafienie dotyczy drona, wieża nie obrywa
    model.apply(event("run.tool_result", { ok: true }));
    for (let i = 0; i < 20; i += 1) model.step(0.1);
    expect(tower.state).not.toBe("hit");
  });

  it("sukces zadania to zestrzelenie drona z eksplozją", () => {
    const { model } = battle();
    model.apply(event("run.finished", { status: "succeeded" }));
    for (let i = 0; i < 5; i += 1) model.step(0.1);
    expect(model.ships.get("r1")?.phase).toBe("sink");
    expect(model.particles.some((p) => p.kind === "flash")).toBe(true);
  });
});
