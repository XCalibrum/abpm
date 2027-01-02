// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { Markdown } from "../../../shared/markdown";

describe("pliki XBPM w odpowiedzi agenta", () => {
  it("pokazuje obraz z /api/files i daje pobrać plik zwykłym linkiem", () => {
    render(
      <MemoryRouter>
        <Markdown text={"![ikona](/api/files/abc-1)\n\n[plan.pdf](/api/files/abc-2?download=1)\n\n![obcy](https://example.com/x.png)"} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("img", { name: "ikona" })).toHaveAttribute("src", "/api/files/abc-1");
    expect(screen.getByRole("link", { name: "plan.pdf" })).toHaveAttribute("href", "/api/files/abc-2?download=1");
    expect(screen.queryByRole("img", { name: "obcy" })).toBeNull();
  });
});
