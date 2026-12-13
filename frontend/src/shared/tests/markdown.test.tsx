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

  it("nie robi linku z adresu, który przeglądarka zamieni na inny serwer", () => {
    expect(links("[a](//zla.example) [b](/\\zla.example) [c](javascript:alert(1))")).toEqual([]);
  });
});
