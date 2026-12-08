// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Card } from "../Card";
import { InfoTip } from "../InfoTip";

describe("InfoTip", () => {
  it("podpowiedź po najechaniu, po dotknięciu (klik) i znika po Esc", async () => {
    const user = userEvent.setup();
    render(<InfoTip text="Szukamy po kolei" label="Więcej: Dopasowanie" />);
    const button = screen.getByRole("button", { name: "Więcej: Dopasowanie" });
    expect(screen.queryByRole("tooltip")).toBeNull();
    fireEvent.mouseEnter(button.parentElement!);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Szukamy po kolei");
    expect(button).toHaveAccessibleDescription("Szukamy po kolei");
    fireEvent.mouseLeave(button.parentElement!);
    expect(screen.queryByRole("tooltip")).toBeNull();
    await user.click(button); // telefon: dotknięcie przypina podpowiedź
    expect(screen.getByRole("tooltip")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("karta z podpowiedzią przy tytule", () => {
    render(
      <Card title="Jak znaleźć rekord" info="Kolejność ma znaczenie" collapseKey="test.info">
        treść
      </Card>,
    );
    expect(screen.getByRole("button", { name: "Więcej informacji: Jak znaleźć rekord" })).toBeInTheDocument();
  });
});
