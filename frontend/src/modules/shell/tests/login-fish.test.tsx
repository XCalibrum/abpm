// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render } from "@testing-library/react";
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

  it("klik w rybkę ją straszy: obraca się i ucieka w przeciwną stronę, a po animationend wraca do ławki", () => {
    const { container } = render(<FishSchool />);
    const fish = container.querySelector<HTMLElement>('[data-species="small"]')!;
    expect(fish.querySelector(".login-fish-tail")).not.toBeNull();
    const inner = fish.firstElementChild as HTMLElement;
    const wasFlipped = inner.classList.contains("login-creature-flip");

    act(() => {
      fish.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    });
    expect(container.querySelectorAll(".login-creature-flee")).toHaveLength(1);
    expect(container.querySelectorAll(".login-creature-turn")).toHaveLength(1);
    // Klik obraca rybkę na przeciwną stronę: klasa flipa się odwraca.
    expect(inner.classList.contains("login-creature-flip")).toBe(!wasFlipped);

    act(() => {
      fish.dispatchEvent(new Event("animationend", { bubbles: true }));
    });
    expect(container.querySelectorAll(".login-creature-flee")).toHaveLength(0);
    expect(container.querySelectorAll(".login-creature-turn")).toHaveLength(0);
    // Po powrocie do ławki ryba znów pływa w swoją standardową stronę.
    expect(inner.classList.contains("login-creature-flip")).toBe(wasFlipped);
    // Wraca zza krawędzi (dodatnie opóźnienie startu trasy), a nie ze środka ekranu.
    expect(parseFloat(fish.style.getPropertyValue("--delay"))).toBeGreaterThan(0);
  });
});