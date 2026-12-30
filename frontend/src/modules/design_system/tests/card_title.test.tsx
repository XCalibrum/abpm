// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Card } from "../Card";

describe("Card: kliknięcie w tytuł", () => {
  it("zwija i rozwija sekcję", () => {
    render(
      <Card title="Narzędzia" initialCollapsed={false}>
        <p>treść</p>
      </Card>,
    );
    fireEvent.click(screen.getByText("Narzędzia"));
    expect(screen.getByRole("button", { name: "Rozwiń: Narzędzia" })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("treść")).not.toBeVisible();
    fireEvent.click(screen.getByText("Narzędzia"));
    expect(screen.getByText("treść")).toBeVisible();
  });
});
