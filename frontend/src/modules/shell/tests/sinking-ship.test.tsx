// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { makeSunkShip, sinkPose } from "../sinkingShip";

describe("tonący statek", () => {
  it("rozmieszczenie jest deterministyczne i omija środek z formularzem", () => {
    expect(makeSunkShip(42)).toEqual(makeSunkShip(42));
    for (let i = 1; i <= 20; i += 1) {
      const { x } = makeSunkShip(i);
      expect(x < 30 || x > 70).toBe(true);
    }
  });

  it("scena zaczyna się na linii wody, a kończy w głębi i niewidocznym statkiem", () => {
    expect(sinkPose(0, 1)).toEqual({ roll: 0, depth: 0, alpha: 0 });
    expect(sinkPose(0.1, 1).depth).toBe(0);
    expect(sinkPose(1, 1).depth).toBeGreaterThan(2);
    expect(sinkPose(1, 1).alpha).toBe(0);
  });
});
