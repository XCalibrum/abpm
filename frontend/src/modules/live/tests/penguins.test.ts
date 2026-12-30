// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import type { LiveEvent, LiveRunSummary } from "@/shared/live";
import { EAT_S, SeaModel } from "../scene/model";

const run: LiveRunSummary = { t: "", run_id: "r1", agent_id: "a", agent_name: "Analityk", avatar: { color: "teal" }, status: "running", parent_run_id: null, conversation_id: null };
const event = (kind: LiveEvent["kind"], extra: Partial<LiveEvent> = {}) => ({ type: "event" as const, event: { kind, run_id: "r1", agent_id: "a", ...extra } as LiveEvent });

function hunt(runs: LiveRunSummary[] = [run, { ...run, run_id: "r2" }]) {
  const model = new SeaModel({ look: "penguins" });
  model.apply({ type: "snapshot", snapshot: { t: "", runs, slots: { used: runs.length, limit: 8 }, queued: 0, last_hour: { runs: 0, failed: 0, avg_ms: 0, cost_usd: 0 } } });
  return { model, penguin: model.octopi.get("a")! };
}

describe("Zatoka w stylu pingwiny", () => {
  it("to pingwin rzuca śnieżką w rybę, a nie ryba w pingwina", () => {
    const { model, penguin } = hunt();
    model.apply(event("run.tool_use"));
    const ball = model.projectiles[0]!;
    expect(ball.homing).toBe(true);
    expect(ball.sx).toBe(penguin.x);
  });

  it("udane zadanie: pingwin skacze na rybę i ją zjada", () => {
    const { model, penguin } = hunt();
    model.apply(event("run.finished", { status: "succeeded" }));
    expect(model.ships.get("r1")?.phase).toBe("eaten");
    expect(penguin.strike).toBeTruthy();
    for (let t = 0; t < EAT_S + 0.2; t += 0.1) model.step(0.1);
    expect(model.ships.has("r1")).toBe(false);
  });

  it("nieudane zadanie: ryba ucieka", () => {
    const { model } = hunt();
    model.apply(event("run.finished", { status: "failed" }));
    expect(model.ships.get("r1")?.phase).toBe("leave");
  });

  it("pingwin nie przegrywa przy ostatnim zadaniu", () => {
    const { model, penguin } = hunt([run]);
    model.apply(event("run.finished", { status: "failed" }));
    expect(penguin.dying).toBeNull();
  });
});
