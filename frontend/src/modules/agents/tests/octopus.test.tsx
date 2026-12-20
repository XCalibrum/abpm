// SPDX-License-Identifier: LicenseRef-ABPM
import { render } from "@testing-library/react";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { setSeason } from "@/shared/season";
import { Octopus } from "../Octopus";

describe("Octopus", () => {
  it("surrounds the head with arms on both sides, not only below it", () => {
    const { container } = render(
      <Octopus color="blue" skills={2} tools={2} knowledge={1} />,
    );
    const paths = [...container.querySelectorAll(".octo-sway > g > path")];
    const tips = paths.map((path) => {
      const end = path.getAttribute("d")?.match(/([\d.]+) ([\d.]+)$/);
      return end ? { x: Number(end[1]), y: Number(end[2]) } : null;
    }).filter((tip): tip is { x: number; y: number } => tip !== null);

    expect(tips).toHaveLength(8);
    expect(tips.some((tip) => tip.x < 30 && tip.y < 80)).toBe(true);
    expect(tips.some((tip) => tip.x > 130 && tip.y < 80)).toBe(true);
  });
});

describe("Octopus wygląd wykonawcy", () => {
  it("domyślnie bez dodatku i ze zwykłymi oczami", () => {
    const svg = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} />).container.querySelector("svg")!;
    expect(svg.hasAttribute("data-accessory")).toBe(false);
    expect(svg.hasAttribute("data-eyes")).toBe(false);
  });

  it("rysuje wybrany dodatek i oczy", () => {
    const { container } = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} accessory="glasses" eyes="star" />);
    const svg = container.querySelector("svg")!;
    expect(svg.getAttribute("data-accessory")).toBe("glasses");
    expect(svg.getAttribute("data-eyes")).toBe("star");
    expect(container.querySelector('g[data-accessory="glasses"]')).not.toBeNull();
    expect(container.querySelector('path[data-eyes="star"]')).not.toBeNull();
  });
});

describe("Octopus pod obciążeniem", () => {
  const arms = (c: HTMLElement) => c.querySelectorAll('[data-active="true"]').length;
  const sway = (c: HTMLElement) => Number.parseFloat((c.querySelector(".octo-sway") as HTMLElement).style.animationDuration);

  it("w spoczynku jest wolna i bez aktywnych macek, pod obciążeniem szybsza i z większą liczbą aktywnych macek", () => {
    const idle = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} load={0} />).container;
    const half = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} load={0.5} />).container;
    const full = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} load={1} />).container;
    expect(arms(idle)).toBe(0);
    expect(arms(half)).toBe(4);
    expect(arms(full)).toBe(8);
    expect(sway(idle)).toBeGreaterThan(sway(half));
    expect(sway(half)).toBeGreaterThan(sway(full));
    expect(idle.querySelector("svg")?.getAttribute("data-load")).toBe("0.00");
  });

  it("bez propsa load zostaje ozdobą bez reakcji", () => {
    const { container } = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} />);
    expect(container.querySelector("svg")?.hasAttribute("data-load")).toBe(false);
    expect((container.querySelector(".octo-sway") as HTMLElement).style.animationDuration).toBe("");
  });

  it("wariant statków pokazuje tyle statków, ile zadań (najwyżej sześć)", () => {
    const some = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} load={0.3} tasks={3} variant="ships" />).container;
    expect(some.querySelectorAll(".octo-ship")).toHaveLength(3);
    expect(arms(some)).toBe(0);
    const many = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} load={1} tasks={20} variant="ships" />).container;
    expect(many.querySelectorAll(".octo-ship")).toHaveLength(6);
  });
});

describe("Octopus dodatek w motywie sezonowym", () => {
  afterEach(() => act(() => setSeason("none")));

  it("w Wigilię czapka wykonawcy zostaje widoczna i staje się świąteczna zamiast czapki Mikołaja", () => {
    act(() => setSeason("christmas"));
    const { container } = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} accessory="hat" />);
    expect(container.querySelector('g[data-accessory="hat"]')?.getAttribute("data-festive")).toBe("true");
    expect(container.querySelector("[data-season-accessory]")).toBeNull();
  });

  it("inny dodatek leży na wierzchu sezonowego, kurczaczek siada obok czapki", () => {
    act(() => setSeason("christmas"));
    const phones = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} accessory="headphones" />).container;
    const santa = phones.querySelector('[data-season-accessory="christmas"]')!;
    const worn = phones.querySelector('g[data-accessory="headphones"]')!;
    expect(santa.compareDocumentPosition(worn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    act(() => setSeason("easter"));
    const hat = render(<Octopus color="blue" skills={0} tools={0} knowledge={0} accessory="hat" />).container;
    expect(hat.querySelector('g[data-accessory="hat"]')).not.toBeNull();
    expect(hat.querySelector('[data-season-accessory="easter"]')?.getAttribute("transform")).toBe("translate(76 -8)");
  });
});
