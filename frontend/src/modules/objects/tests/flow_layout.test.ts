// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { arrange } from "../flowLayout";

const flow = (edges: string, start: string[] = []) => ({ edges: edges.split(" ").map((e) => ({ source: e[0]!, target: e[1]! })), start, positions: {} });

describe("auto layout przejść", () => {
  it("układa warstwami od startowej, powroty nie psują kolejności", () => {
    const at = arrange(["c", "b", "a"], flow("ab ba bc cb", ["a"]), false);
    expect(at.a!.y).toBeLessThan(at.b!.y);
    expect(at.b!.y).toBeLessThan(at.c!.y);
    const across = arrange(["c", "b", "a"], flow("ab bc", ["a"]), true);
    expect(across.a!.x).toBeLessThan(across.b!.x);
    expect(across.a!.y).toBe(across.c!.y);
  });

  it("powrót przez warstwę też ma wolną drogę", () => {
    const at = arrange(["a", "b", "c"], flow("ab bc ca", ["a"]), false);
    expect(Math.abs(at.b!.x - at.a!.x)).toBeGreaterThanOrEqual(110);
  });

  it("strzałka przez warstwę odsuwa kafelek z jej drogi, luźna wartość trafia na koniec", () => {
    const at = arrange(["a", "b", "c", "d"], flow("ab bc ac", ["a"]), false);
    expect(at.a!.x).toBe(at.c!.x);
    expect(Math.abs(at.b!.x - at.a!.x)).toBeGreaterThanOrEqual(110);
    expect(at.d!.y).toBeGreaterThan(at.c!.y);
  });
});
