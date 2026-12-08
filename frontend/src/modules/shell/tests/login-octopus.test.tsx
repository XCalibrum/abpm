import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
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
