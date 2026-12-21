// SPDX-License-Identifier: LicenseRef-ABPM
import { render } from "@testing-library/react";
import { Markdown } from "../markdown";

function links(text: string) {
  const { container } = render(<Markdown text={text} />);
  return [...container.querySelectorAll("a")].map((a) => a.getAttribute("href"));
}

describe("Markdown: linki z odpowiedzi agenta", () => {
  it("zostawia adresy http(s) i ekrany XBPM", () => {
    expect(links("[agent](/agents/a1) oraz [strona](https://example.com/x)")).toEqual(["/agents/a1", "https://example.com/x"]);
  });

  it("wstawia obraz wyniku agenta, a obraz z internetu zamienia w link", () => {
    const { container } = render(<Markdown text={"![wykres](/api/artifacts/a-1/preview) ![zdalny](https://example.com/x.png) ![zły](/api/artifacts/a-1/download)"} />);
    expect([...container.querySelectorAll("img")].map((i) => i.getAttribute("src"))).toEqual(["/api/artifacts/a-1/preview"]);
    expect([...container.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual(["https://example.com/x.png", "/api/artifacts/a-1/download"]);
  });

  it("odwołanie do pliku z katalogu roboczego po nazwie trafia do wyników runu", () => {
    const files = [
      { id: "i1", name: "wykres.png", location: "out/wykres.png" },
      { id: "d1", name: "raport.pdf", location: "raport.pdf" },
    ];
    const { container } = render(<Markdown files={files} text={"![wykres](out/wykres.png) [raport](./raport.pdf) ![brak](nie-ma.png) [x](nie-ma.pdf)"} />);
    expect([...container.querySelectorAll("img")].map((i) => i.getAttribute("src"))).toEqual(["/api/artifacts/i1/preview"]);
    expect([...container.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual(["/api/artifacts/d1/download"]);
    expect(container.textContent).toContain("brak");
  });

  it("nie robi linku z adresu, który przeglądarka zamieni na inny serwer", () => {
    expect(links("[a](//zla.example) [b](/\\zla.example) [c](javascript:alert(1))")).toEqual([]);
  });
});
