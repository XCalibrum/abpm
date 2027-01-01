// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { installFlowPolyfills } from "@/modules/process_editor/tests/flow-polyfills";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { fromForm, toForm } from "../builder";
import type { ObjectField } from "../ObjectsPage";
import { allowedValues, canControl, narrowFields, pruneValues } from "../valueRules";

installFlowPolyfills();

const choice = (key: string, options: string[], extra: Partial<ObjectField> = {}): ObjectField => ({ key, label: key.toUpperCase(), type: "choice", required: false, unique: false, filterable: false, options: options.map((o) => ({ key: o, label: o })), ...extra });

const A = choice("a", ["A1", "A2"]);
const B = choice("b", ["B1", "B2", "B3"], { required: true, controlled_by: "a", dependency: { A1: ["B1", "B2"] } });
const C = choice("c", ["C1", "C2"], { controlled_by: "b", dependency: { B2: ["C1"] } });
const STATUS = choice("status", ["A", "B", "C"], { transitions: { edges: [{ source: "A", target: "B" }], start: ["A"], positions: {} } });
const options = (fields: ObjectField[], key: string) => fields.find((f) => f.key === key)!.options.map((o) => o.key);

describe("reguły wartości w przeglądarce", () => {
  it("lista zależna zawęża opcje i czyści cały łańcuch po zmianie sterującego", () => {
    const fields = [A, B, C];
    expect(options(narrowFields(fields, { a: "A1" }), "b")).toEqual(["B1", "B2"]);
    const empty = narrowFields(fields, { a: "A2" })[1]!;
    expect(empty.options).toEqual([]);
    expect(empty.required).toBe(false);
    expect(pruneValues(fields, { a: "A1", b: "B2", c: "C1" }, { a: "A2", b: "B2", c: "C1" })).toEqual({ a: "A2", b: "", c: "" });
    // bez pola sterującego w formularzu nie zawęża
    expect(allowedValues([B], {}, "b")).toBeNull();
    expect(canControl(fields, A, C)).toBe(false);
    expect(canControl(fields, C, A)).toBe(true);
  });

  it("przejścia liczone od zapisanej wartości, a typ zawęża inne listy", () => {
    expect(options(narrowFields([STATUS], {}, {}), "status")).toEqual(["A"]);
    expect(options(narrowFields([STATUS], { status: "A" }, { status: "A" }), "status")).toEqual(["A", "B"]);
    expect(options(narrowFields([STATUS], { status: "A" }), "status")).toEqual(["A", "B", "C"]);
    const type = choice("object_type", ["firma", "osoba"], { record_type: true, type_values: { firma: { a: ["A2"] } } });
    expect(options(narrowFields([type, A], { object_type: "firma" }), "a")).toEqual(["A2"]);
    expect(options(narrowFields([type, A], { object_type: "osoba" }), "a")).toEqual(["A1", "A2"]);
  });

  it("kreator pól nie gubi ustawień list przy zapisie", () => {
    const { fields } = fromForm(toForm([A, B, STATUS], null), String);
    expect(fields[1]).toMatchObject({ controlled_by: "a", dependency: { A1: ["B1", "B2"] } });
    expect(fields[2]!.transitions?.edges).toHaveLength(1);
  });
});

const OBJECT = { id: "o1", key: "sprawa", name: "Sprawa", description: "", revision: "r1", version: 1, published_version: 1, has_unpublished_changes: false, editable: true, fields: [A, choice("b", ["B1", "B2"]), STATUS] };

function mock(object: unknown = OBJECT) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /objects/o1": () => ({ json: object }),
    "PUT /objects/o1": (body) => ({ json: { ...(object as object), ...(body as object), revision: "r2" } }),
    "PUT /objects/o1/rules": () => ({ json: OBJECT }),
    "POST /objects/o1/rules/check": () => ({ json: { error: "" } }),
  });
}
const put = (calls: ReturnType<typeof mock>) => calls.filter((c) => c.method === "PUT").at(-1)?.body as { fields: ObjectField[] };

describe("podstrony list wyboru", () => {
  it("przejścia: dodanie na diagram i usunięcie połączenia zapisują szkic", async () => {
    const calls = mock();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/fields/status/flow" });
    await user.click(await screen.findByRole("button", { name: "Dodaj na diagram: C" }));
    await waitFor(() => expect(put(calls)?.fields[2]!.transitions?.positions).toHaveProperty("C"));
    await user.click(screen.getByRole("button", { name: "Usuń przejście z A na B" }));
    await waitFor(() => expect(put(calls).fields[2]!.transitions?.edges).toEqual([]));
  });

  it("zależność: wybór pola sterującego i wrzucenie wartości do puli", async () => {
    const calls = mock();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/fields/b/values" });
    await user.click(await screen.findByRole("radio", { name: "A" }));
    const values = await screen.findByRole("region", { name: "B" });
    await user.click(within(values).getByRole("button", { name: "B2" }));
    await user.click(screen.getByRole("button", { name: "Dodaj B2 do: A1" }));
    await waitFor(() => expect(put(calls).fields[1]).toMatchObject({ controlled_by: "a", dependency: { A1: ["B2"] } }));
  });

  it("typy obiektu: pierwszy typ tworzy pole systemowe", async () => {
    const calls = mock();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/types" });
    await user.type(await screen.findByLabelText("Nazwa pierwszego typu"), "Firma");
    await user.click(screen.getByRole("button", { name: "Utwórz typy" }));
    await waitFor(() => expect(put(calls)?.fields[0]).toMatchObject({ key: "object_type", record_type: true, options: [{ key: "firma", label: "Firma" }] }));
  });

  it("reguła walidacji z formułą: wstawia pole i zapisuje całą listę reguł", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const calls = mock();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/rules/_new" });
    await user.type(await screen.findByLabelText(/^Nazwa reguły/), "Stop");
    await user.click(screen.getByRole("radio", { name: "Formuła" }));
    await user.click(screen.getByRole("button", { name: "Wstaw pole STATUS" }));
    await user.type(screen.getByLabelText("Błąd, gdy"), ' == "C"');
    await user.type(screen.getByLabelText(/^Komunikat błędu/), "Nie.");
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ rules: [{ key: "", name: "Stop", formula: 'status == "C"', when: null, message: "Nie.", field: "", active: true }] }));
    localStorage.removeItem("abpm.advanced");
  });

  it("reguła walidacji: warunek buduje się jak filtr, bez pola na tekst formuły", async () => {
    mock();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/rules/_new" });
    await user.click(await screen.findByRole("button", { name: "Edytuj filtr: Błąd, gdy" }));
    expect(screen.getByRole("button", { name: /^Dodaj warunek/ })).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Formuła" })).not.toBeInTheDocument();
  });
});
