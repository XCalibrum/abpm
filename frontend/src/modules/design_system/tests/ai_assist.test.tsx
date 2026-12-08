// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { mockApi } from "@/test/utils";
import { TextField } from "../TextField";

function Harness() {
  const [value, setValue] = useState("stary opis");
  return (
    <>
      <TextField assist label="Opis" value={value} onCommit={setValue} />
      <output data-testid="value">{value}</output>
    </>
  );
}

describe("asystent AI pola tekstowego", () => {
  it("ikona otwiera małe okno, Enter wysyła polecenie, wynik podmienia tekst, Cofnij przywraca", async () => {
    let release: () => void = () => undefined;
    const calls = mockApi({
      "POST /forms/assist-text": () =>
        new Promise((resolve) => {
          release = () => resolve({ json: { text: "nowy opis" } });
        }),
    });
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Asystent AI: Opis" }));
    const dialog = screen.getByRole("dialog", { name: "Co zrobić z polem „Opis”?" });
    await user.type(screen.getByLabelText("Polecenie dla AI"), "skróć{Enter}");
    expect(dialog).not.toBeInTheDocument();
    // w trakcie: klepsydra zamiast ikony
    expect(await screen.findByRole("button", { name: "AI poprawia tekst…" })).toBeDisabled();
    expect(calls[0]?.body).toEqual({ instruction: "skróć", text: "stary opis", format: "plain" });
    release();
    await waitFor(() => expect(screen.getByTestId("value")).toHaveTextContent("nowy opis"));
    await user.click(screen.getByRole("button", { name: "Cofnij" }));
    expect(screen.getByTestId("value")).toHaveTextContent("stary opis");
    expect(screen.queryByRole("button", { name: "Cofnij" })).toBeNull();
  });
});
