// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { orbit } from "../scene/draw";
import type { Projectile } from "../scene/model";

const ball = (id: number): Projectile => ({ id, kind: "ball", sx: 0.2, sy: 0.8, ex: 0.5, ey: 0.5, t: 1, dur: 0.8, arc: 0.1, state: "pending", fate: null, agentId: "a1", runId: "r1" });

describe("orbit", () => {
  it("startuje tam, gdzie kula doleciała", () => {
    expect(orbit(ball(1), 0, 1000, 500, 120)).toMatchObject({ x: 500, y: 250 });
  });

  it("krąży, a wiele kul naraz rozkłada się w różnych miejscach i odległościach", () => {
    const at = (id: number, waited: number) => orbit(ball(id), waited, 1000, 500, 120);
    expect(Math.hypot(at(1, 2).x - at(1, 2.5).x, at(1, 2).y - at(1, 2.5).y)).toBeGreaterThan(5);
    const dist = Array.from({ length: 30 }, (_, i) => Math.hypot(at(i + 1, 3).x - 500, at(i + 1, 3).y - 250));
    expect(Math.max(...dist) - Math.min(...dist)).toBeGreaterThan(40);
    expect(Math.max(...dist)).toBeLessThan(150);
  });
});
