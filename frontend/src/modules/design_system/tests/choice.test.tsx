// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { ChoiceField } from "../ChoiceField";

const many = Array.from({ length: 9 }, (_, i) => ({ value: `p${i}`, label: `Proces ${i}` }));

function Host({ choices, onPick }: { choices: { value: string; label: string }[]; onPick: (v: string) => void }) {
  const [value, setValue] = useState<string | null>(null);
  return <ChoiceField label="Domyślny proces" choices={choices} value={value} onChange={(v) => { setValue(v); onPick(v); }} />;
}

describe("ChoiceField", () => {
  it("do 5 opcji wybiera się w miejscu", async () => {
    const picked: string[] = [];
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    renderApp(<Host choices={many.slice(0, 3)} onPick={(v) => picked.push(v)} />);
    await userEvent.setup().click(screen.getByRole("radio", { name: "Proces 1" }));
    expect(picked).toEqual(["p1"]);
    expect(screen.queryByRole("button", { name: "Wybierz: Domyślny proces" })).not.toBeInTheDocument();
  });

  it("powyżej 5: przycisk z bieżącą wartością, okno z szukaniem, wybór zamyka okno", async () => {
    const picked: string[] = [];
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    const user = userEvent.setup();
    renderApp(<Host choices={many} onPick={(v) => picked.push(v)} />);
    const trigger = screen.getByRole("button", { name: "Wybierz: Domyślny proces" });
    expect(trigger).toHaveTextContent("Nic nie wybrane");
    await user.click(trigger);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("radiogroup", { name: "Domyślny proces" })).toBeInTheDocument();
    expect(within(dialog).queryByText("Proces 8")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Szukaj po nazwie"), "proces 8");
    expect(await within(dialog).findByText("Proces 8")).toBeInTheDocument();
    expect(within(dialog).queryByText("Proces 0")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("radio", { name: "Proces 8" }));
    expect(picked).toEqual(["p8"]);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wybierz: Domyślny proces" })).toHaveTextContent("Proces 8");
  });

  it("przycisk pokazuje pełną nazwę bez ucinania", () => {
    const long = "Obsługa błędów zamówień hurtowych z ponowieniem wysyłki i powiadomieniem opiekuna klienta w dziale";
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    renderApp(<ChoiceField label="Domyślny proces" choices={[...many, { value: "x", label: long }]} value="x" onChange={() => undefined} />);
    const text = screen.getByText(long);
    expect(text.className).not.toMatch(/truncate|whitespace-nowrap/);
    expect(text.className).toMatch(/break-words/);
  });
});
