// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { Form } from "@/modules/forms";
import type { HumanTask } from "../runsApi";

const FORM: Form = {
  sections: [
    {
      title: "",
      fields: [
        { key: "orderid", label: "OrderId", type: "text" as const, required: true, help: "", options: [] },
        { key: "klient", label: "Klient", type: "text" as const, required: true, help: "", options: [] },
      ],
    },
  ],
};
const START: HumanTask = {
  id: "t1",
  run_id: "case1",
  step_id: "repair",
  kind: "repair",
  title: "Wznów proces: Zamówienie",
  body: "Zdarzenie nie uruchomiło procesu.",
  final: false,
  status: "open",
  created_at: "2026-12-02T10:00:00Z",
  form: FORM,
  undecided: ["klient"],
  prefill: {
    orderid: "1",
    $repair: {
      case: "case1",
      kind: "start",
      ai: true,
      confidence: 62,
      process_id: "p1",
      events: 2,
      fields: { orderid: { path: "Id", confidence: 95, reason: "Id zamówienia" } },
      tables: { products: 3 },
      warnings: ["Pole „Ref” nie istnieje w zdarzeniu."],
    },
  },
};
const PROCESS: HumanTask = {
  id: "t2",
  run_id: "case1",
  step_id: "process",
  kind: "repair_process",
  title: "Popraw proces: Zamówienie",
  body: "Asystent proponuje poprawić proces.",
  final: false,
  status: "open",
  created_at: "2026-12-02T10:00:00Z",
  form: null,
  prefill: {
    $repair: {
      case: "case1",
      kind: "step",
      process_id: "p1",
      modes: ["continue", "run"],
      changes: [{ title: "Start procesu: parametr „OrderId”", before: "Ref", after: "pole zdarzenia „Id”" }],
    },
  },
};

function api(tasks: HumanTask[], extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /tasks": () => ({ json: { items: tasks } }),
    "GET /results?limit=1": () => ({ json: { items: [], unread: 0 } }),
    ...extra,
  });
}

describe("Asystent napraw", () => {
  it("zadanie wznowienia pokazuje pewność, źródła i ostrzeżenia, a wartości wysyła po poprawce", async () => {
    const user = userEvent.setup();
    const calls = api([START], { "POST /tasks/t1/complete": () => ({ json: { ...START, status: "done" } }) });
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByText("Pewność AI: 62%")).toBeInTheDocument();
    expect(screen.getByText("Pole „Ref” nie istnieje w zdarzeniu.")).toBeInTheDocument();
    expect(screen.getByText(/z pola „Id”/)).toBeInTheDocument();
    expect(screen.getByText("Pewność AI: 95%")).toBeInTheDocument();
    expect(screen.getByText("Tabela „products”: 3 wierszy ze zdarzenia")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Otwórz proces" })).toHaveAttribute("href", "/processes/p1");
    await user.type(screen.getByLabelText(/Klient/), "Acme");
    await user.click(screen.getByRole("button", { name: "Uruchom proces z tymi danymi" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/tasks/t1/complete")).toBe(true));
    const sent = calls.find((c) => c.path === "/tasks/t1/complete")?.body as { decision: string; values: Record<string, unknown> };
    expect(sent.decision).toBe("approve");
    expect(sent.values).toMatchObject({ orderid: "1", klient: "Acme" });
  });

  it("odrzucenie wysyła powód", async () => {
    const user = userEvent.setup();
    const calls = api([START], { "POST /tasks/t1/complete": () => ({ json: { ...START, status: "done" } }) });
    renderApp(<App />, { route: "/tasks" });
    await user.type(await screen.findByLabelText("Powód odrzucenia (opcjonalnie)"), "Dane testowe");
    await user.click(screen.getByRole("button", { name: "Odrzuć zdarzenie" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/tasks/t1/complete")).toBe(true));
    expect(calls.find((c) => c.path === "/tasks/t1/complete")?.body).toMatchObject({ decision: "reject", text: "Dane testowe" });
  });

  it("zadanie zmiany procesu pokazuje było i będzie oraz dwa tryby", async () => {
    const user = userEvent.setup();
    const calls = api([PROCESS], { "POST /tasks/t2/complete": () => ({ json: { ...PROCESS, status: "done" } }) });
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByText("Było: Ref")).toBeInTheDocument();
    expect(screen.getByText("Będzie: pole zdarzenia „Id”")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zastosuj i wykonaj proces" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Zastosuj" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Zastosuj i kontynuuj proces" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/tasks/t2/complete")).toBe(true));
    expect(calls.find((c) => c.path === "/tasks/t2/complete")?.body).toEqual({ decision: "approve", values: { mode: "continue" } });
  });

  it("zadanie bez prostej poprawki oferuje zlecenie agentowi", async () => {
    const user = userEvent.setup();
    const task: HumanTask = { ...PROCESS, prefill: { $repair: { ...(PROCESS.prefill?.["$repair"] as object), modes: ["agent"], changes: [] } } };
    const calls = api([task], { "POST /tasks/t2/complete": () => ({ json: { ...task, status: "done" } }) });
    renderApp(<App />, { route: "/tasks" });
    await user.click(await screen.findByRole("button", { name: "Zleć agentowi poprawę" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/tasks/t2/complete")).toBe(true));
    expect(calls.find((c) => c.path === "/tasks/t2/complete")?.body).toEqual({ decision: "approve", values: { mode: "agent" } });
  });

  it("filtr „Czekają na decyzję” pyta o przebiegi z czekającą sprawą", async () => {
    const user = userEvent.setup();
    const calls = api([], {
      "GET /process-runs?limit=50&offset=0": () => ({ json: { items: [], total: 0 } }),
      "GET /process-runs?limit=50&offset=0&status=failed&repair=true": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/runs" });
    await user.click(await screen.findByRole("radio", { name: "Czekają na decyzję" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/process-runs?limit=50&offset=0&status=failed&repair=true")).toBe(true));
  });

  it("błędy startu bez przebiegu są pod listą przebiegów, z linkiem do procesu", async () => {
    const user = userEvent.setup();
    api([], {
      "GET /process-runs?limit=50&offset=0": () => ({ json: { items: [], total: 0 } }),
      "GET /repair/cases?all=true&no_run=true": () => ({
        json: {
          items: [
            { id: "c1", kind: "start", status: "resolved", process_id: "p1", process_name: "Zamówienie", run_id: null, step_title: "", error: "Proces ma uwagi do poprawy.", events: 3, proposal: { ai: true, confidence: 88 }, resolution: { process: "applied" }, created_at: "2026-12-02T10:00:00Z", resolved_at: null },
          ],
        },
      }),
    });
    renderApp(<App />, { route: "/runs" });
    await user.click(await screen.findByText("Błędy startu poddane naprawie (1)"));
    const row = await screen.findByRole("link", { name: "Zamówienie" });
    expect(row).toHaveAttribute("href", "/processes/p1");
    expect(screen.getByText(/rozstrzygnięta · proces poprawiony · 3 zdarzeń · Pewność AI: 88%/)).toBeInTheDocument();
  });

  it("stary adres historii napraw prowadzi do przebiegów", async () => {
    api([], {
      "GET /process-runs?limit=50&offset=0": () => ({ json: { items: [], total: 0 } }),
      "GET /repair/cases?all=true&no_run=true": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/repairs" });
    expect(await screen.findByText("Nic jeszcze nie uruchomiono.")).toBeInTheDocument();
  });

  it("przebieg czekający na decyzję jest oznaczony na liście", async () => {
    api([], {
      "GET /process-runs": () => ({
        json: {
          items: [{ id: "r1", process_id: "p1", process_version: 1, name: "Zamówienie", status: "failed", current_step: "s", current_title: "Zapis", input: "", summary: "", error: "Błąd", repair: { case: "c1" }, wake_at: null, created_at: "2026-12-02T10:00:00Z", finished_at: null }],
          total: 1,
        },
      }),
    });
    renderApp(<App />, { route: "/runs" });
    expect(await screen.findByRole("link", { name: /Zamówienie/ })).toHaveTextContent("Czeka na decyzję");
  });
});
