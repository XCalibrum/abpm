// SPDX-License-Identifier: LicenseRef-ABPM
import { act, fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LoginOctopus, octopusPalette } from "../LoginOctopus";

describe("octopusPalette", () => {
  it("buduje spójną, stonowaną paletę z jednego odcienia", () => {
    const p = octopusPalette(200);
    expect(p.bodyTop).toBe("hsl(200, 58%, 85%)");
    expect(p.bodyBottom).toBe("hsl(200, 46%, 57%)");
    expect(p.cheek).toBe("hsl(200, 62%, 61%)");
    expect(p.sucker).toBe("hsl(200, 46%, 91%)");
  });

  it("normalizuje odcień do zakresu 0–359", () => {
    expect(octopusPalette(360).bodyTop).toBe(octopusPalette(0).bodyTop);
    expect(octopusPalette(-20).bodyTop).toBe(octopusPalette(340).bodyTop);
  });
});

describe("LoginOctopus", () => {
  it("maluje ciało i macki losowym odcieniem (hsl) przy każdym odświeżeniu", () => {
    const { container } = render(<LoginOctopus mood="idle" />);
    const stops = [...container.querySelectorAll("stop")].map((s) => s.getAttribute("stop-color") ?? "");
    expect(stops.filter((c) => c.startsWith("hsl("))).toHaveLength(4); // gradienty lo-body i lo-arm
    expect(stops.every((c) => c === "#fff" || c.startsWith("hsl("))).toBe(true);
  });
});
describe("LoginOctopus — interakcje", () => {
  it("klik w głowę macha którąś macką na powitanie, za każdym razem inną", () => {
    const { container } = render(<LoginOctopus mood="idle" />);
    const head = container.querySelector(".login-octo-head")!;
    const arms = [...container.querySelectorAll<SVGPathElement>(".login-octo-arm")];
    expect(arms).toHaveLength(6);
    // Głowa i maczugi są klikalne (pointer-events/cursor), reszta svg nie przechwytuje klików.
    expect(head.classList.contains("login-octo-clickable")).toBe(true);
    expect(arms.every((a) => a.classList.contains("login-octo-clickable"))).toBe(true);

    fireEvent.click(head);
    expect(arms[0]!.classList.contains("login-octo-arm-wave")).toBe(true);

    fireEvent.click(head);
    expect(arms[0]!.classList.contains("login-octo-arm-wave")).toBe(false);
    expect(arms[1]!.classList.contains("login-octo-arm-wave")).toBe(true);
  });

  it("klik w mackę chowa ją za głowę i causuje uśmiech, a po chwili wstydliwie wraca", () => {
    vi.useFakeTimers();
    try {
      const { container } = render(<LoginOctopus mood="idle" />);
      const arms = [...container.querySelectorAll<SVGPathElement>(".login-octo-arm")];
      const smile = () => container.querySelector('path[d="M 110 84 Q 120 96, 130 84 Z"]');

      expect(smile()).toBeNull(); // neutralne usta przy mood idle
      fireEvent.click(arms[2]!);
      expect(arms[2]!.classList.contains("login-octo-arm-hide")).toBe(true);
      expect(smile()).not.toBeNull(); // uśmiech, dopóki maczuga schowana
      expect(arms.some((a) => a.classList.contains("login-octo-arm-wave"))).toBe(false); // klik w mackę nie macha głową

      act(() => {
        vi.advanceTimersByTime(2600);
      });
      expect(arms[2]!.classList.contains("login-octo-arm-hide")).toBe(false);
      expect(arms[2]!.classList.contains("login-octo-arm-show")).toBe(true);

      fireEvent(arms[2]!, new Event("animationend", { bubbles: true }));
      expect(arms[2]!.classList.contains("login-octo-arm-show")).toBe(false);
      expect(smile()).toBeNull(); // maczuga wróciła — usta jak przed dotknięciem
    } finally {
      vi.useRealTimers();
    }
  });
});
