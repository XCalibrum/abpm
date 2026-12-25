// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { RunDetail, RunEffect } from "../runsApi";

const TITLE = "Co ten przebieg zrobił na zewnątrz";
const RUN: RunDetail = { id: "r1", process_id: "p1", process_version: 1, name: "Zakupy", status: "succeeded", current_step: null, current_title: null, input: "", summary: "", error: null, wake_at: null, created_at: "2026-12-25T10:00:00Z", finished_at: "2026-12-25T10:05:00Z", steps: [], tasks: [], result: "", handled_error: null };
const EFFECT: RunEffect = { id: "e1", agent_run_id: "a1", process_run_id: "r1", step_id: "kup", step_title: "Kup towar", service_id: "s1", service_name: "Sklep", operation: "create_order", title: "Utwórz zamówienie", effect_class: "reversible", outcome: "done", status: 201, error: null, args: '{"sku": "A1"}', args_truncated: false, started_at: "2026-12-25T10:01:00Z", duration_ms: 120 };

function open(effects: Handler) {
  const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /process-runs/r1": () => ({ json: RUN }), "GET /process-runs/r1/effects": effects });
  renderApp(<App />, { route: "/runs/r1" });
  return calls;
}
const asked = (calls: { path: string }[]) => waitFor(() => expect(calls.some((c) => c.path.startsWith("/process-runs/r1/effects"))).toBe(true));

describe("skutki przebiegu", () => {
  it("pokazuje wywołania, klasę, niepewny wynik i zakres listy", async () => {
    const slow: RunEffect = { ...EFFECT, id: "e2", title: "Wyślij fakturę", effect_class: "unknown", outcome: "uncertain", status: null, error: "Usługa nie odpowiedziała w wyznaczonym czasie." };
    open(() => ({ json: { items: [EFFECT, slow], total: 2, uncertain: 1 } }));
    const card = await screen.findByRole("region", { name: TITLE });
    const [first, second] = within(card).getAllByRole("listitem");
    expect(first).toHaveTextContent(/Utwórz zamówienie \(Sklep\).*Odwracalny.*wykonane.*Kup towar · kod 201/);
    expect(second).toHaveTextContent(/Nieustalony.*niepewne.*Usługa nie odpowiedziała/);
    expect(within(card).getByText(/Niepewne wywołania: 1/)).toBeVisible();
    expect(within(card).getByText(/nie obejmuje wywołań zewnętrznych serwerów MCP ani narzędzi wbudowanych/)).toBeVisible();
    await userEvent.setup().click(within(first!).getByText("Dane wywołania"));
    expect(within(first!).getByText('{"sku": "A1"}')).toBeVisible();
  });

  it("bez skutków nie ma karty", async () => {
    const calls = open(() => ({ json: { items: [], total: 0, uncertain: 0 } }));
    expect(await screen.findByRole("button", { name: "Usuń" })).toBeInTheDocument();
    await asked(calls);
    expect(screen.queryByRole("region", { name: TITLE })).not.toBeInTheDocument();
  });

  it("nieudane wczytanie nie wygląda jak brak skutków", async () => {
    open(() => ({ status: 500, json: { error: { code: "internal", message: "Błąd serwera.", issues: [] } } }));
    expect(await screen.findByText(/Nie udało się wczytać listy skutków/)).toBeVisible();
  });
});
