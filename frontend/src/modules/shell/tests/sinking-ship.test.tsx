// SPDX-License-Identifier: LicenseRef-ABPM
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SinkingShips, makeSunkShip } from "../SinkingShip";

describe("SinkingShips", () => {
  it("rysuje jeden statek na każde zatopione próby", () => {
    const { container } = render(<SinkingShips ships={[makeSunkShip(1), makeSunkShip(2), makeSunkShip(3)]} />);
    expect(container.querySelectorAll(".login-sinking")).toHaveLength(3);
  });

  it("rozmieszczenie jest deterministyczne: to samo ziarno daje tę samą pozycję", () => {
    const a = render(<SinkingShips ships={[makeSunkShip(42)]} />).container.innerHTML;
    const b = render(<SinkingShips ships={[makeSunkShip(42)]} />).container.innerHTML;
    expect(a).toBe(b);
  });

  it("każda próba topi statek w innym miejscu", () => {
    const xs = Array.from({ length: 20 }, (_, i) => makeSunkShip(i + 1).x);
    expect(new Set(xs).size).toBe(20);
  });
});