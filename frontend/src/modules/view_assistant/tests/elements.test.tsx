// SPDX-License-Identifier: LicenseRef-ABPM
/** Pozycje list: po treści z zewnątrz usunięcie, przeniesienie i kopia czekają na przycisk. */
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/utils";
import { Confirms, type Confirm } from "../panelParts";

const ASK: Confirm = { id: "q1", op: "element", action: "delete", folder: "", status: "pending", object: "Agenci", items: ["Stary"], message: "" };

describe("pytanie o pozycje listy", () => {
  it.each([
    [{}, "Usunąć? (Agenci)", "Usuń"],
    [{ action: "move", folder: "Archiwum" }, "Przenieść do: Archiwum? (Agenci)", "Przenieś"],
    [{ action: "move" }, "Przenieść do: katalog główny? (Agenci)", "Przenieś"],
    [{ action: "duplicate" }, "Powielić? (Agenci)", "Powiel"],
  ] as const)("%o", async (over, title, button) => {
    const answer = vi.fn();
    renderApp(<Confirms items={[{ ...ASK, ...over }]} notes={{}} busy={false} onAnswer={answer} />);
    const box = within(screen.getByRole("region", { name: title }));
    expect(box.getByText("Stary")).toBeInTheDocument();
    await userEvent.click(box.getByRole("button", { name: button }));
    expect(answer).toHaveBeenCalledWith(expect.objectContaining({ id: "q1" }), true);
  });
});
