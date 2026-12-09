// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Card } from "../Card";

describe("Card z błędem walidacji", () => {
  it("zwinięta karta rozwija się sama i pokazuje błędy", () => {
    document.cookie = `abpm_cards=${encodeURIComponent(JSON.stringify({ "test.card": true }))}; path=/`;
    const { rerender } = render(
      <Card title="Narzędzia" collapseKey="test.card">
        <p>treść</p>
      </Card>,
    );
    expect(screen.getByRole("button", { name: /Narzędzia/ })).toHaveAttribute("aria-expanded", "false");
    rerender(
      <Card title="Narzędzia" collapseKey="test.card" invalid={["To narzędzie nie istnieje. Wybierz je ponownie."]}>
        <p>treść</p>
      </Card>,
    );
    expect(screen.getByRole("button", { name: /Narzędzia/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("To narzędzie nie istnieje. Wybierz je ponownie.")).toBeVisible();
    expect(screen.getByRole("region", { name: "Narzędzia" })).toHaveClass("border-danger");
    document.cookie = "abpm_cards=; path=/; max-age=0";
  });
});
