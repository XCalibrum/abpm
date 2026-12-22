// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { insertStep, moveStep, setAssistant, type ProcessDetail, type ProcessSpec } from "../processApi";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(() => installFlowPolyfills());

const SPEC: ProcessSpec = {
  name: "Zgłoszenia",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [{ id: "s1", pool: "p1", kind: "task", title: "Analiza", instructions: "", max_rounds: 3 }],
  edges: [],
  start: "s1",
};
const POOLS = [{ id: "p1", name: "Analityk", agent_id: "a1", agent_name: "Analityk", avatar: { color: "teal" as const, variant: 0 }, missing: false }];

function detail(spec: ProcessSpec): ProcessDetail {
  return { id: "w1", name: spec.name, description: "", pools: POOLS, step_count: spec.steps.length, ready: false, issue_count: 0, version: 1, published_version: 1, has_unpublished_changes: false, updated_at: "", spec, issues: [] };
}

describe("Zadanie manualne w edytorze procesu", () => {
  it("krok manualny trafia do poola systemowego z pustym formularzem (jedna sekcja)", () => {
    const added = insertStep(SPEC, { after: "s1", pool: "p1" }, "manual", "Dane klienta");
    expect(added).not.toBeNull();
    const step = added?.spec.steps.find((s) => s.id === added.id);
    expect(step).toMatchObject({ pool: "system", kind: "manual", form: { sections: [{ title: "", fields: [] }] } });
    expect(added?.spec.pools.at(-1)).toMatchObject({ id: "system", system: true });
  });

  it("asystenta daje tylko świadomy wybór toru, a przestawienie kroku go nie gubi", () => {
    const added = insertStep(SPEC, { after: "s1", pool: "p1", assistant: true }, "manual", "Dane klienta")!;
    expect(added.spec.steps.find((s) => s.id === added.id)?.pool).toBe("p1");
    const moved = moveStep(added.spec, added.id, { before: "s1", pool: "p1" });
    expect(moved?.steps.find((s) => s.id === added.id)?.pool).toBe("p1");
    const back = setAssistant(added.spec, added.id, null);
    expect(back.steps.find((s) => s.id === added.id)?.pool).toBe("system");
    const other = setAssistant(back, added.id, "a2");
    expect(other.pools.find((p) => p.id === other.steps.find((s) => s.id === added.id)?.pool)?.agent_id).toBe("a2");
    expect(other.pools.at(-1)?.system).not.toBe(true);
  });

  it("kreator formularza zapisuje pola w kroku — tylko etykiety, bez zmiennych", async () => {
    const user = userEvent.setup();
    const manual = insertStep(SPEC, { after: "s1", pool: "p1" }, "manual", "Dane klienta")?.spec as ProcessSpec;
    const id = manual.steps.find((s) => s.kind === "manual")?.id as string;
    let saved: ProcessSpec | undefined;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes/w1": () => ({ json: detail(manual) }),
      "PUT /processes/w1": (body) => ((saved = body as ProcessSpec), { json: detail(saved) }),
    });
    renderApp(<App />, { route: `/processes/w1/steps/${id}/form` });
    await user.click(await screen.findByRole("button", { name: "Dodaj pole: Tekst" }));
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    const label = screen.getByLabelText(/^Etykieta/);
    await user.clear(label);
    await user.type(label, "Imię klienta");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toBeDefined());
    const form = saved?.steps.find((s) => s.id === id)?.form;
    expect(form?.sections[0]?.fields[0]).toMatchObject({ label: "Imię klienta", type: "text", required: true });
  });

  it("formularz z błędem (wybór bez opcji) blokuje zapis", async () => {
    const user = userEvent.setup();
    const manual = insertStep(SPEC, { after: "s1", pool: "p1" }, "manual", "Dane klienta")?.spec as ProcessSpec;
    const id = manual.steps.find((s) => s.kind === "manual")?.id as string;
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /processes/w1": () => ({ json: detail(manual) }) });
    renderApp(<App />, { route: `/processes/w1/steps/${id}/form` });
    await user.click(await screen.findByRole("button", { name: "Dodaj pole: Wybór jednej opcji" }));
    expect(screen.getByRole("button", { name: "Zapisz" })).toBeDisabled();
    // obok błędu pola może pojawić się powiadomienie o zapisie (też role=alert), więc szukamy po treści
    expect(screen.getByText("Dodaj co najmniej jedną opcję.")).toHaveAttribute("role", "alert");
  });

  it("krok podglądu: „Zaproponuj widok z AI” wstawia formularz zaproponowany przez AI do kreatora", async () => {
    const user = userEvent.setup();
    const added = insertStep(SPEC, { after: "s1", pool: "p1" }, "review", "Wyniki");
    const spec = added?.spec as ProcessSpec;
    const id = added?.id as string;
    let sent: { step_id?: string } = {};
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes/w1": () => ({ json: detail(spec) }),
      "POST /process-runs/suggest-form": (body) => {
        sent = body as { step_id?: string };
        return { json: { form: { read_only: true, sections: [{ title: "", columns: 2, fields: [{ key: "kursy", label: "Kursy z NBP", type: "table", required: false, help: "", options: [], source: "step", step: "s1", part: "table", ai: false, prompt: "", value: "", columns: [{ key: "waluta", label: "Waluta" }], select: "none", field: "", editable: false }] }] } } };
      },
    });
    renderApp(<App />, { route: `/processes/w1/steps/${id}/form` });
    await user.click(await screen.findByRole("button", { name: "Zaproponuj widok z AI" }));
    await waitFor(() => expect(sent.step_id).toBe(id));
    expect((await screen.findAllByText(/Kursy z NBP/)).length).toBeGreaterThan(0);
  });

  it("kliknięcie kroku manualnego albo podglądu od razu otwiera formularz, z ustawieniami kroku nad nim", async () => {
    const user = userEvent.setup();
    const added = insertStep(SPEC, { after: "s1", pool: "p1" }, "review", "Wyniki");
    const spec = added?.spec as ProcessSpec;
    const id = added?.id as string;
    let saved: ProcessSpec | undefined;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes/w1": () => ({ json: detail(spec) }),
      "PUT /processes/w1": (body) => ((saved = body as ProcessSpec), { json: detail(saved) }),
    });
    renderApp(<App />, { route: `/processes/w1/steps/${id}` });
    // bez pośredniego ekranu: od razu kreator formularza z nazwą kroku i przełącznikiem „można odrzucić”
    expect(await screen.findByRole("button", { name: "Dodaj pole: Tekst" })).toBeInTheDocument();
    const title = screen.getByLabelText("Nazwa kroku");
    await user.clear(title);
    await user.type(title, "Kursy dla człowieka");
    // „Można odrzucić” zależy od „Tylko do odczytu” i leży w tym samym miejscu
    expect(screen.queryByRole("switch", { name: /odrzuc/i })).toBeNull();
    await user.click(screen.getByRole("switch", { name: "Tylko do odczytu" }));
    await user.click(screen.getByRole("switch", { name: /odrzuc/i }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toBeDefined());
    expect(saved?.steps.find((s) => s.id === id)).toMatchObject({ title: "Kursy dla człowieka", allow_reject: false });
  });
});

describe("Element „Obiekt” w formularzu zadania manualnego", () => {
  it("dodany z palety: wybór typu obiektu nadaje etykietę i zapisuje się w formularzu kroku", async () => {
    const user = userEvent.setup();
    const manual = insertStep(SPEC, { after: "s1", pool: "p1" }, "manual", "Zamówienie")?.spec as ProcessSpec;
    const id = manual.steps.find((s) => s.kind === "manual")?.id as string;
    let saved: ProcessSpec | undefined;
    const object = { id: "o1", name: "Klient", fields: [{ key: "nip", label: "NIP", type: "text", unique: true, required: false, options: [] }] };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [object], total: 1 } }),
      "GET /objects/o1": () => ({ json: object }),
      "GET /processes/w1": () => ({ json: detail(manual) }),
      "PUT /processes/w1": (body) => ((saved = body as ProcessSpec), { json: detail(saved) }),
    });
    renderApp(<App />, { route: `/processes/w1/steps/${id}/form` });
    await user.click(await screen.findByRole("button", { name: "Dodaj pole: Obiekt" }));
    expect(screen.queryByText("Formularz obiektu")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    await user.click(await screen.findByRole("radio", { name: "Klient" }));
    expect(await screen.findByText("Które rekordy dla tej instancji")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText(/^Etykieta/)).toHaveValue("Klient"));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toBeDefined());
    expect(saved?.steps.find((s) => s.id === id)?.form?.sections[0]?.fields[0]).toMatchObject({ type: "object", object_id: "o1", label: "Klient", save: true });
  });
});

describe("Krok „Publikuj wynik”", () => {
  it("trafia do poola systemowego z pustym formularzem i bez czekania na człowieka", () => {
    const added = insertStep(SPEC, { after: "s1", pool: "p1" }, "publish", "Wynik AML");
    const step = added?.spec.steps.find((s) => s.id === added.id);
    expect(step).toMatchObject({ pool: "system", kind: "publish", form: { sections: [{ title: "", fields: [] }] }, result_status: "", result_search: [] });
  });

  it("publikacja: domyślnie nowy wynik, aktualizacja pod przełącznikiem, status jako pole formularza", async () => {
    const user = userEvent.setup();
    const added = insertStep(SPEC, { after: "s1", pool: "p1" }, "publish", "Wynik AML");
    const spec = added?.spec as ProcessSpec;
    const id = added?.id as string;
    let saved: ProcessSpec | undefined;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects?limit=100": () => ({ json: { items: [] } }),
      "GET /processes/w1": () => ({ json: detail(spec) }),
      "PUT /processes/w1": (body) => ((saved = body as ProcessSpec), { json: detail(saved) }),
    });
    renderApp(<App />, { route: `/processes/w1/steps/${id}/form` });
    const card = await screen.findByRole("region", { name: "Nowy wynik czy aktualizacja" });
    // bez osobnej sekcji „Status”, wyszukanie rekordu ukryte do włączenia aktualizacji
    expect(screen.queryByRole("region", { name: "Status" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Wybierz źródło: Status/ })).toBeNull();
    expect(within(card).queryByText("Gdy nie znajdziemy wyniku")).toBeNull();
    await user.click(within(card).getByRole("switch", { name: "Aktualizuj istniejący rekord" }));
    expect(within(card).getByText(/Szukamy ostatniego wyniku tego kroku/)).toBeInTheDocument();
    await user.click(within(card).getByRole("radio", { name: "Zatrzymaj krok z błędem" }));
    await user.click(screen.getByRole("button", { name: "Dodaj pole: Status" }));
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    const label = screen.getByLabelText(/^Etykieta/);
    await user.clear(label);
    await user.type(label, "Status oceny");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toBeDefined());
    const step = saved?.steps.find((s) => s.id === id);
    expect(step).toMatchObject({ result_update: true, result_missing: "error", result_status: "" });
    expect(step?.form?.sections[0]?.fields[0]).toMatchObject({ label: "Status oceny", type: "status", required: false });
  });
});
