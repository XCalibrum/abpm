// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { RelatedList } from "../RelatedList";

const items = (n: number) => Array.from({ length: n }, (_, i) => ({ id: `p${i + 1}`, name: `Proces ${i + 1}`, to: `/processes/p${i + 1}` }));
const show = (n: number) =>
  render(
    <MemoryRouter>
      <RelatedList label="Procesy" items={items(n)} />
    </MemoryRouter>,
  );

describe("RelatedList", () => {
  it("do 10 pozycji nie pokazuje stronicowania", () => {
    show(10);
    const table = within(screen.getByRole("table"));
    expect(table.getAllByRole("link", { name: /^Proces/ })).toHaveLength(10);
    expect(table.getByRole("link", { name: "Przejdź do: Proces 3" })).toHaveAttribute("href", "/processes/p3");
    expect(screen.queryByRole("button", { name: "Następna strona" })).not.toBeInTheDocument();
  });

  it("dłuższa lista jest stronicowana po 10 z licznikiem zakresu", async () => {
    const user = userEvent.setup();
    show(25);
    expect(screen.getByText("1–10 z 25")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Poprzednia strona" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Następna strona" }));
    expect(screen.getByText("11–20 z 25")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Proces 11" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Proces 1" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Następna strona" }));
    expect(screen.getByText("21–25 z 25")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Następna strona" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Poprzednia strona" }));
    expect(screen.getByText("11–20 z 25")).toBeInTheDocument();
  });
});
