import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FishSchool } from "../LoginFish";

describe("FishSchool", () => {
  it("maluje ławkę: 14 małych rybek, dwa rekiny i dwa wieloryby", () => {
    const { container } = render(<FishSchool />);
    expect(container.querySelectorAll(".login-creature")).toHaveLength(18);
    expect(container.querySelectorAll('[data-species="small"]')).toHaveLength(14);
    expect(container.querySelectorAll('[data-species="shark"]')).toHaveLength(2);
    expect(container.querySelectorAll('[data-species="whale"]')).toHaveLength(2);
    expect(container.querySelectorAll(".login-fish-eye")).toHaveLength(18);
  });

  it("scena jest deterministyczna — identyczna przy każdym renderze (bez losowania w renderze)", () => {
    const first = render(<FishSchool />).container.innerHTML;
    const second = render(<FishSchool />).container.innerHTML;
    expect(first).toBe(second);
  });
});