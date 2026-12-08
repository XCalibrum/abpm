// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import { PickerChoiceField, PickerField, type PickerSource } from "../PickerField";

interface Row {
  id: string;
  name: string;
  folder_id: string | null;
}
const SOURCE: PickerSource<Row> = { path: "/things", folderScope: "knowledge", toItem: (r) => ({ id: r.id, label: r.name, folder_id: r.folder_id }) };
const rows = (n: number, folder: string | null, prefix: string): Row[] => Array.from({ length: n }, (_, i) => ({ id: `${prefix}${i}`, name: `${prefix} ${String(i).padStart(3, "0")}`, folder_id: folder }));

function Host() {
  const [value, setValue] = useState<string[]>([]);
  return <PickerField label="Wiedza" source={SOURCE} value={value} onChange={setValue} empty={<p>pusto</p>} addLabel="Dodaj…" />;
}

describe("PickerField", () => {
  it("do 5 elementów pokazuje przełączniki w miejscu", async () => {
    mockApi({ "GET /folders": () => ({ json: { items: [] } }), "GET /things": () => ({ json: { items: rows(3, null, "Rz"), total: 3 } }) });
    renderApp(<Host />);
    expect(await screen.findByText("Rz 000")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Dodaj…" })).not.toBeInTheDocument();
  });

  it("powyżej 5 otwiera okno z drzewem, stronami i szukaniem", async () => {
    const all = rows(45, null, "Rz");
    const inFolder = rows(3, "f1", "Fo");
    const calls = mockApi({
      "GET /folders": () => ({ json: { items: [{ id: "f1", name: "Marketing", parent_id: null, scope: "knowledge" }] } }),
      ...Object.fromEntries(
        ["", "?limit=6", "?folder_id=root&limit=20&offset=0", "?folder_id=root&limit=20&offset=20", "?folder_id=f1&limit=20&offset=0", "?q=Fo&limit=20&offset=0"].map((q) => [
          `GET /things${q}`,
          () => {
            const p = new URLSearchParams(q);
            const offset = Number(p.get("offset") ?? 0);
            const pool = p.get("folder_id") === "f1" ? inFolder : p.get("q") ? inFolder : all;
            const limit = Number(p.get("limit") ?? 20);
            return { json: { items: pool.slice(offset, offset + limit), total: pool.length } };
          },
        ]),
      ),
    });
    renderApp(<Host />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Dodaj…" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Rz 000")).toBeInTheDocument();
    expect(within(dialog).getByText("1–20 z 45")).toBeInTheDocument();
    expect(within(dialog).queryByText("Rz 020")).not.toBeInTheDocument(); // leniwie: tylko pierwsza strona
    await user.click(within(dialog).getByRole("button", { name: /Następne/ }));
    expect(await within(dialog).findByText("Rz 020")).toBeInTheDocument();
    expect(within(dialog).getByText("21–40 z 45")).toBeInTheDocument();
    // folder ładuje swoją zawartość dopiero po rozwinięciu
    expect(calls.some((c) => c.path.includes("folder_id=f1"))).toBe(false);
    await user.click(within(dialog).getByRole("button", { name: /Marketing/ }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("folder_id=f1"))).toBe(true));
    // szukanie zawęża do wyników w całym zasobie
    await user.type(within(dialog).getByLabelText("Szukaj po nazwie"), "Fo");
    await waitFor(() => expect(within(dialog).queryByText("Rz 020")).not.toBeInTheDocument());
    expect(within(dialog).getByText("Fo 000")).toBeInTheDocument();
  });

  it("wybór w oknie trafia do podsumowania z możliwością usunięcia", async () => {
    const all = rows(30, null, "Rz");
    mockApi({
      "GET /folders": () => ({ json: { items: [] } }),
      "GET /things?limit=6": () => ({ json: { items: all.slice(0, 5), total: 30 } }),
      "GET /things?folder_id=root&limit=20&offset=0": () => ({ json: { items: all.slice(0, 20), total: 30 } }),
    });
    renderApp(<Host />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Dodaj…" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("switch", { name: "Rz 002" }));
    await user.keyboard("{Escape}");
    expect(await screen.findByText("Wybrano: 1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Usuń „Rz 002”/ }));
    expect(await screen.findByText("Wybrano: 0")).toBeInTheDocument();
  });
});

describe("PickerChoiceField", () => {
  it("powyżej 5: przycisk z bieżącą wartością, okno z folderem i szukaniem, wybór zamyka okno", async () => {
    const all = rows(100, null, "Obiekt");
    const inFolder = rows(2, "f1", "Klient");
    mockApi({
      "GET /folders": () => ({ json: { items: [{ id: "f1", name: "CRM", parent_id: null, scope: "knowledge" }] } }),
      ...Object.fromEntries(
        ["?limit=6", "?folder_id=root&limit=20&offset=0", "?folder_id=f1&limit=20&offset=0", "?q=Klient&limit=20&offset=0"].map((q) => [
          `GET /things${q}`,
          () => {
            const p = new URLSearchParams(q);
            const pool = p.get("folder_id") === "f1" || p.get("q") ? inFolder : all;
            return { json: { items: pool.slice(0, Number(p.get("limit"))), total: pool.length } };
          },
        ]),
      ),
    });
    function One() {
      const [value, setValue] = useState<string | null>(null);
      return <PickerChoiceField label="Obiekt" source={SOURCE} value={value} onChange={setValue} />;
    }
    const user = userEvent.setup();
    renderApp(<One />);
    await user.click(await screen.findByRole("button", { name: "Wybierz: Obiekt" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("CRM")).toBeInTheDocument();
    await user.type(within(dialog).getByRole("textbox", { name: "Szukaj po nazwie" }), "Klient");
    await user.click(await within(dialog).findByRole("radio", { name: /Klient 001/ }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Wybierz: Obiekt" })).toHaveTextContent("Klient 001");
  });
});
