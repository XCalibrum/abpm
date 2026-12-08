// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { FilterBuilder } from "../FilterBuilder";
import { describeFilter, emptyFilter, pruneFilter, toFilterTree, type FilterGroup } from "../filterExpr";

const FIELDS = [
  { key: "status", label: "Status" },
  { key: "kwota", label: "Kwota" },
  ...Array.from({ length: 120 }, (_, i) => ({ key: `pole_${i}`, label: `Pole ${i}` })),
];
const WORDS = { and: "I", or: "LUB", contains: "zawiera", missing: "?" };
const label = (k: string) => FIELDS.find((f) => f.key === k)?.label ?? k;

describe("wyrażenie filtra", () => {
  it("dawna lista z group staje się drzewem, opis ma nawiasy", () => {
    const tree = toFilterTree([
      { field: "status", op: "eq", value: "Nowe", group: 1 },
      { field: "status", op: "eq", value: "Otwarte", group: 1 },
      { field: "kwota", op: "gt", value: 1000 },
    ]);
    expect(describeFilter(tree, label, String, WORDS)).toBe("(Status = Nowe LUB Status = Otwarte) I Kwota > 1000");
    expect(pruneFilter({ op: "and", items: [{ field: "", op: "eq", value: "" }, { op: "or", items: [] }] })).toEqual(emptyFilter());
  });
});

describe("FilterBuilder", () => {
  it("buduje (A LUB B) I C w oknie, pole wybiera z okna z szukaniem i ostatnio używanymi", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    const seen: FilterGroup[] = [];
    function Host() {
      const [value, setValue] = useState<FilterGroup>(emptyFilter);
      return (
        <FilterBuilder
          label="Filtr"
          fields={FIELDS}
          value={value}
          recentKey="test"
          onChange={(v) => {
            seen.push(v);
            setValue(v);
          }}
        />
      );
    }
    const user = userEvent.setup();
    renderApp(<Host />);
    expect(screen.getByTestId("filter-summary")).toHaveTextContent("Bez filtra");
    await user.click(screen.getByRole("button", { name: "Edytuj filtr: Filtr" }));
    const box = await screen.findByRole("dialog", { name: "Filtr" });
    await user.click(within(box).getByRole("button", { name: "Dodaj grupę: Grupa 1" }));
    await user.click(within(box).getByRole("button", { name: "Dodaj warunek: Grupa 2" }));
    await user.click(within(box).getByRole("button", { name: "Dodaj warunek: Grupa 1" }));

    const pick = async (cond: string, query: string, field: string) => {
      await user.click(within(box).getByRole("button", { name: `Pole: ${cond}` }));
      const picker = await screen.findByRole("dialog", { name: "Wybierz pole" });
      expect(within(picker).getAllByRole("button").length).toBeLessThan(60); // nie wszystkie 122 pola naraz
      if (query) await user.type(within(picker).getByRole("textbox", { name: "Szukaj pola" }), query);
      await user.click(within(picker).getAllByRole("button", { name: field })[0]!);
    };
    await pick("Warunek 1 w grupie 2", "stat", "Status");
    await user.type(within(box).getByLabelText("Wartość: Warunek 1 w grupie 2"), "Nowe");
    await pick("Warunek 2 w grupie 2", "", "Status"); // ostatnio używane na górze
    await user.type(within(box).getByLabelText("Wartość: Warunek 2 w grupie 2"), "Otwarte");
    await pick("Warunek 1 w grupie 1", "kwo", "Kwota");
    await user.click(within(within(box).getByRole("radiogroup", { name: "Porównanie: Warunek 1 w grupie 1" })).getByRole("radio", { name: ">" }));
    await user.type(within(box).getByLabelText("Wartość: Warunek 1 w grupie 1"), "1000");
    await user.click(within(box).getByRole("button", { name: "Gotowe" }));
    expect(screen.getByTestId("filter-summary")).toHaveTextContent("(Status = Nowe LUB Status = Otwarte) I Kwota > 1000");
    expect(seen.at(-1)).toEqual({
      op: "and",
      items: [
        { op: "or", items: [{ field: "status", op: "eq", value: "Nowe" }, { field: "status", op: "eq", value: "Otwarte" }] },
        { field: "kwota", op: "gt", value: "1000" },
      ],
    });
  });

  it("przełączenie na Którykolwiek (LUB) zmienia łączenie z I na LUB", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    const seen: FilterGroup[] = [];
    function Host() {
      const [value, setValue] = useState<FilterGroup>(emptyFilter);
      return <FilterBuilder label="Filtr" fields={FIELDS} value={value} recentKey="test" onChange={(v) => { seen.push(v); setValue(v); }} />;
    }
    const user = userEvent.setup();
    renderApp(<Host />);
    await user.click(screen.getByRole("button", { name: "Edytuj filtr: Filtr" }));
    const box = await screen.findByRole("dialog", { name: "Filtr" });
    await user.click(within(box).getByRole("radio", { name: "Którykolwiek (LUB)" }));
    expect(seen.at(-1)?.op).toBe("or");
  });

  it("bez wybranego pola ukrywa porównanie, po polu pokazuje krótkie symbole operatorów", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    const seen: FilterGroup[] = [];
    function Host() {
      const [value, setValue] = useState<FilterGroup>(emptyFilter);
      return <FilterBuilder label="Filtr" fields={FIELDS} value={value} recentKey="test2" onChange={(v) => { seen.push(v); setValue(v); }} />;
    }
    const user = userEvent.setup();
    renderApp(<Host />);
    await user.click(screen.getByRole("button", { name: "Edytuj filtr: Filtr" }));
    const box = await screen.findByRole("dialog", { name: "Filtr" });
    expect(within(box).getAllByRole("button", { name: "Dodaj warunek: Grupa 1" })).toHaveLength(1); // jedna linia w nagłówku, bez duplikatu pod listą
    await user.click(within(box).getByRole("button", { name: "Dodaj warunek: Grupa 1" }));
    expect(within(box).queryByRole("radiogroup", { name: "Porównanie: Warunek 1 w grupie 1" })).not.toBeInTheDocument();
    await user.click(within(box).getByRole("button", { name: "Pole: Warunek 1 w grupie 1" }));
    const picker = await screen.findByRole("dialog", { name: "Wybierz pole" });
    await user.click(within(picker).getAllByRole("button", { name: "Status" })[0]!);
    const ops = within(box).getByRole("radiogroup", { name: "Porównanie: Warunek 1 w grupie 1" });
    expect(within(ops).getByRole("radio", { name: "=" })).toBeInTheDocument();
    expect(within(ops).getByRole("radio", { name: "zawiera" })).toBeInTheDocument();
    await user.click(within(ops).getByRole("radio", { name: "zawiera" }));
    expect(seen.at(-1)?.items.at(0)).toEqual({ field: "status", op: "contains", value: "" });
  });
});

describe("opsFor", () => {
  it("tekst bez porównań mniejsze i większe, liczba bez zawiera", async () => {
    const { opsFor } = await import("../filterExpr");
    expect(opsFor("text")).toEqual(["eq", "ne", "contains"]);
    expect(opsFor("number")).not.toContain("contains");
    expect(opsFor("choice")).toEqual(["eq", "ne"]);
    expect(opsFor(undefined)).toHaveLength(7);
  });
});
