// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { RunDetail, RunEffect } from "../runsApi";

const TITLE = "Co ten przebieg zrobił na zewnątrz";
const RUN: RunDetail = { id: "r1", process_id: "p1", process_version: 1, name: "Zakupy", status: "succeeded", current_step: null, current_title: null, input: "", summary: "", error: null, wake_at: null, created_at: "2026-12-25T10:00:00Z", finished_at: "2026-12-25T10:05:00Z", steps: [], tasks: [], result: "", handled_error: null };
const EFFECT: RunEffect = { id: "e1", agent_run_id: "a1", process_run_id: "r1", step_id: "kup", step_title: "Kup towar", service_id: "s1", service_name: "Sklep", operation: "create_order", title: "Utwórz zamówienie", effect_class: "reversible", outcome: "done", status: 201, error: null, args: '{"sku": "A1"}', args_truncated: false, started_at: "2026-12-25T10:01:00Z", duration_ms: 120, kind: "service", send_at: null, undecided: false };
const list = (items: RunEffect[], extra = {}) => ({ json: { items, total: items.length, uncertain: items.filter((e) => e.outcome === "uncertain").length, waiting: items.filter((e) => e.outcome === "waiting").length, can_decide: true, ...extra } });

function open(effects: Handler) {
  const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /process-runs/r1": () => ({ json: RUN }), "GET /process-runs/r1/effects": effects });
  renderApp(<App />, { route: "/runs/r1" });
  return calls;
}
const asked = (calls: { path: string }[]) => waitFor(() => expect(calls.some((c) => c.path.startsWith("/process-runs/r1/effects"))).toBe(true));

describe("skutki przebiegu", () => {
  it("pokazuje wywołania, klasę, niepewny wynik i zakres listy", async () => {
    const slow: RunEffect = { ...EFFECT, id: "e2", title: "Wyślij fakturę", effect_class: "unknown", outcome: "uncertain", status: null, error: "Usługa nie odpowiedziała w wyznaczonym czasie." };
    open(() => list([EFFECT, slow]));
    const card = await screen.findByRole("region", { name: TITLE });
    const [first, second] = within(card).getAllByRole("listitem");
    expect(first).toHaveTextContent(/Utwórz zamówienie \(Sklep\).*Odwracalny.*wykonane.*Kup towar · kod 201/);
    expect(second).toHaveTextContent(/Nieustalony.*niepewne.*Usługa nie odpowiedziała/);
    expect(within(card).getByText(/Niepewne wywołania: 1/)).toBeVisible();
    expect(within(card).getByText(/nie obejmuje wywołań zewnętrznych serwerów MCP/)).toBeVisible();
    await userEvent.setup().click(within(first!).getByText("Dane wywołania"));
    expect(within(first!).getByText('{"sku": "A1"}')).toBeVisible();
  });

  it("bez skutków nie ma karty", async () => {
    const calls = open(() => list([]));
    expect(await screen.findByRole("button", { name: "Usuń" })).toBeInTheDocument();
    await asked(calls);
    expect(screen.queryByRole("region", { name: TITLE })).not.toBeInTheDocument();
  });

  it("czekający skutek ma odliczanie i przycisk zatrzymania", async () => {
    const waiting: RunEffect = { ...EFFECT, outcome: "waiting", status: null, send_at: new Date(Date.now() + 200_000).toISOString() };
    let current = waiting;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /process-runs/r1": () => ({ json: { ...RUN, status: "waiting_time", waiting_effect: true } }),
      "GET /process-runs/r1/effects": () => list([current]),
      "POST /effects/e1/stop": () => {
        current = { ...waiting, outcome: "stopped", error: "Zatrzymano w poczekalni (Admin). Nic nie wyszło." };
        return { json: current };
      },
    });
    renderApp(<App />, { route: "/runs/r1" });
    const card = await screen.findByRole("region", { name: TITLE });
    expect(screen.getByText("Czeka w poczekalni")).toBeVisible();
    expect(within(card).getByText(/Wyjdzie .*, za 3 min/)).toBeVisible();
    await userEvent.setup().click(within(card).getByRole("button", { name: "Zatrzymaj: Utwórz zamówienie" }));
    expect(await within(card).findByText(/Nic nie wyszło/)).toBeVisible();
    expect(within(card).queryByRole("button", { name: /Zatrzymaj/ })).not.toBeInTheDocument();
    expect(calls.filter((c) => c.path === "/effects/e1/stop")).toHaveLength(1);
  });

  it("spóźnione zatrzymanie mówi dlaczego, a niepewny wynik rozstrzyga człowiek", async () => {
    const user = userEvent.setup();
    const late: RunEffect = { ...EFFECT, outcome: "waiting", status: null, send_at: new Date().toISOString() };
    const unclear: RunEffect = { ...EFFECT, id: "e2", title: "Zleć przelew", outcome: "uncertain", status: 500, undecided: true };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /process-runs/r1": () => ({ json: RUN }),
      "GET /process-runs/r1/effects": () => list([late, unclear]),
      "POST /effects/e1/stop": () => ({ status: 409, json: { error: { code: "effects.too_late", message: "Za późno, ten skutek właśnie wychodzi.", issues: [] } } }),
      "POST /effects/e2/resolve": () => ({ json: unclear }),
    });
    renderApp(<App />, { route: "/runs/r1" });
    await user.click(await screen.findByRole("button", { name: "Zatrzymaj: Utwórz zamówienie" }));
    const card = screen.getByRole("region", { name: TITLE });
    expect(await within(card).findByRole("alert")).toHaveTextContent("Za późno, ten skutek właśnie wychodzi.");
    await user.click(within(screen.getByRole("group", { name: "Rozstrzygnij wynik: Zleć przelew" })).getByRole("button", { name: "Nie wykonało się" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/effects/e2/resolve")?.body).toEqual({ happened: false }));
  });

  it("osoba bez prawa do decyzji nie ma przycisków", async () => {
    const waiting: RunEffect = { ...EFFECT, outcome: "waiting", send_at: new Date(Date.now() + 60_000).toISOString() };
    open(() => list([waiting], { can_decide: false }));
    expect(await screen.findByText(/Wyjdzie/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /Zatrzymaj/ })).not.toBeInTheDocument();
  });

  it("lista przebiegów pokazuje poczekalnię, także skutki z rozmów", async () => {
    const letter: RunEffect = { ...EFFECT, kind: "mail", process_run_id: null, title: "Raport", outcome: "waiting", send_at: new Date(Date.now() + 60_000).toISOString() };
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /process-runs": () => ({ json: { items: [], total: 0 } }), "GET /processes": () => ({ json: { items: [] } }), "GET /effects/waiting": () => ({ json: { items: [letter], total: 1 } }) });
    renderApp(<App />, { route: "/runs" });
    const card = await screen.findByRole("region", { name: "Poczekalnia" });
    expect(within(card).getByText("(Poczta)")).toBeVisible();
    expect(within(card).getByRole("button", { name: "Zatrzymaj: Raport" })).toBeEnabled();
  });

  it("nieudane wczytanie nie wygląda jak brak skutków", async () => {
    open(() => ({ status: 500, json: { error: { code: "internal", message: "Błąd serwera.", issues: [] } } }));
    expect(await screen.findByText(/Nie udało się wczytać listy skutków/)).toBeVisible();
  });
});
