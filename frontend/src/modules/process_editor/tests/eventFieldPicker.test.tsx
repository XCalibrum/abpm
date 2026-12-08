// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { mockApi } from "@/test/utils";
import { EventFieldPicker } from "../EventFieldPicker";

const ORDER = { id: "e89d", Id: "1", orderproduct: [{ id: "d31d", Order: "e89d", ProductId: "9a6d" }] };

describe("Wybór pola zdarzenia", () => {
  it("kliknięcie pola w drzewie przykładu zwraca jego ścieżkę", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /trigger-services/event-sample": () => ({ json: { payload: ORDER } }) });
    const onPick = vi.fn();
    render(<EventFieldPicker open onClose={() => undefined} label="Klient" value="" event="NewOrder" table={false} onPick={onPick} />);
    await user.click(await screen.findByTitle("Id"));
    expect(onPick).toHaveBeenCalledWith("Id");
  });

  it("dla tabeli można wybrać listę obiektów, pola skalarnych nie", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /trigger-services/event-sample": () => ({ json: { payload: ORDER } }) });
    const onPick = vi.fn();
    render(<EventFieldPicker open onClose={() => undefined} label="Wiersze" value="" event="NewOrder" table onPick={onPick} />);
    expect(await screen.findByTitle("id")).toBeDisabled();
    const list = await screen.findByTitle("orderproduct");
    expect(list).toBeEnabled();
    await user.click(list);
    expect(onPick).toHaveBeenCalledWith("orderproduct");
  });

  it("bez przykładu mówi, skąd go wziąć", async () => {
    mockApi({ "GET /trigger-services/event-sample": () => ({ json: { payload: null } }) });
    render(<EventFieldPicker open onClose={() => undefined} label="Klient" value="" event="Inne" table={false} onPick={() => undefined} />);
    await waitFor(() => expect(screen.getByText(/Brak przykładu zdarzenia/)).toBeInTheDocument());
  });
  it("wybór kolumny pokazuje pola pierwszego wiersza listy, także zagnieżdżone", async () => {
    const user = userEvent.setup();
    const nested = { orderproduct: [{ Order: "1", ProductId: { IBAN: "123", nazwa: "Suszarka" } }] };
    mockApi({ "GET /trigger-services/event-sample": () => ({ json: { payload: nested } }) });
    const onPick = vi.fn();
    render(<EventFieldPicker open onClose={() => undefined} label="IBAN" value="" event="Nested" table={false} rowOf="orderproduct" onPick={onPick} />);
    await user.click(await screen.findByTitle("ProductId.IBAN"));
    expect(onPick).toHaveBeenCalledWith("ProductId.IBAN");
  });
});