// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { FormPage } from "../FormPage";
import { InputField } from "../InputField";
import { Switch } from "../Switch";

const pause = () => new Promise((r) => setTimeout(r, 600));

function Edit({ save }: { save: (body: { name: string; code: string; on: boolean }) => boolean }) {
  const [name, setName] = useState("Ala");
  const [code, setCode] = useState("");
  const [on, setOn] = useState(false);
  const body = { name, code, on };
  return (
    <FormPage title="Element" crumbs={[]} cancelTo="/" autoSave={body} onSubmit={() => save(body)}>
      <InputField label="Nazwa" value={name} onChange={setName} />
      <InputField label="Kod" value={code} onChange={setCode} />
      <Switch label="Włączony" checked={on} onChange={setOn} />
    </FormPage>
  );
}

const show = (save: Parameters<typeof Edit>[0]["save"]) =>
  render(
    <MemoryRouter>
      <Edit save={save} />
    </MemoryRouter>,
  );

describe("zapis bez przycisku", () => {
  it("nie ma Zapisz ani Anuluj i samo wczytanie nic nie zapisuje", async () => {
    const save = vi.fn(() => true);
    show(save);
    await pause();
    expect(screen.queryByRole("button", { name: "Zapisz" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Anuluj" })).not.toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });

  it("przełącznik zapisuje się od razu", async () => {
    const save = vi.fn(() => true);
    show(save);
    await userEvent.click(screen.getByRole("switch", { name: "Włączony" }));
    await waitFor(() => expect(save.mock.calls).toEqual([[{ name: "Ala", code: "", on: true }]]));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("pole zapisuje się po wyjściu z niego, także przy przejściu do następnego", async () => {
    const save = vi.fn(() => true);
    show(save);
    await userEvent.type(screen.getByLabelText("Nazwa"), " Kot");
    await pause();
    expect(save).not.toHaveBeenCalled();
    await userEvent.tab();
    await waitFor(() => expect(save.mock.calls).toEqual([[{ name: "Ala Kot", code: "", on: false }]]));
  });

  it("Enter zapisuje bez wychodzenia z pola", async () => {
    const save = vi.fn(() => true);
    show(save);
    await userEvent.type(screen.getByLabelText("Kod"), "x{Enter}");
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
  });

  it("opuszczenie widoku dopisuje niezapisaną zmianę", async () => {
    const save = vi.fn(() => true);
    const view = show(save);
    await userEvent.type(screen.getByLabelText("Nazwa"), "!");
    view.unmount();
    expect(save.mock.calls).toEqual([[{ name: "Ala!", code: "", on: false }]]);
  });

  it("nieudany zapis mówi o tym i pozwala ponowić", async () => {
    const save = vi.fn(() => false);
    show(save);
    await userEvent.click(screen.getByRole("switch", { name: "Włączony" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Nie zapisano"));
    save.mockReturnValue(true);
    await userEvent.click(screen.getByRole("button", { name: "Ponów zapis" }));
    await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
    expect(save).toHaveBeenCalledTimes(2);
  });
});
