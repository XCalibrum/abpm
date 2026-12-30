// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import type { ForeignFinding, ForeignGroup, RunDetail } from "../runsApi";

const TITLE = "Obce wartości, które sterują narzędziem";
const RUN: RunDetail = { id: "r1", process_id: "p1", process_version: 1, name: "Zwroty", status: "succeeded", current_step: null, current_title: null, input: "", summary: "", error: null, wake_at: null, created_at: "2026-12-25T10:00:00Z", finished_at: "2026-12-25T10:05:00Z", steps: [], tasks: [], result: "", handled_error: null };
const FINDING: ForeignFinding = { id: "f1", agent_run_id: null, process_run_id: "r1", step_id: "wyslij", step_title: "Wyślij odpowiedź", via: "step", service_id: "s1", service_name: "Poczta", tool: "send", title: "Wyślij wiadomość", argument: "body.to", kind: "recipient", value: "obcy@example.com", sources: [{ kind: "web_form", name: "Zgłoszenia" }], confirmed: true, created_at: "2026-12-25T10:01:00Z" };
const GROUP: ForeignGroup = { ...FINDING, process_id: "p1", process_name: "Zwroty", calls: 7, runs: 5 };
const ME = { "GET /me": () => ({ json: ADMIN }) };

describe("obce wartości sterujące narzędziem", () => {
  it("karta przebiegu pokazuje argument, wartość i skąd przyszła", async () => {
    mockApi({ ...ME, "GET /process-runs/r1": () => ({ json: RUN }), "GET /process-runs/r1/taint": () => ({ json: { items: [FINDING], total: 1, labels: {} } }) });
    renderApp(<App />, { route: "/runs/r1" });
    const card = await screen.findByRole("region", { name: TITLE });
    expect(within(card).getByRole("listitem")).toHaveTextContent(/Wyślij wiadomość \(Poczta\).*widział człowiek.*adresat.*body\.to = obcy@example\.com.*Skąd: formularz Zgłoszenia.*Wyślij odpowiedź · krok procesu/);
  });

  it("bez obserwacji nie ma karty, a błąd jest widoczny", async () => {
    const calls = mockApi({ ...ME, "GET /process-runs/r1": () => ({ json: RUN }), "GET /process-runs/r1/taint": () => ({ json: { items: [], total: 0, labels: {} } }) });
    const view = renderApp(<App />, { route: "/runs/r1" });
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/process-runs/r1/taint"))).toBe(true));
    expect(screen.queryByRole("region", { name: TITLE })).not.toBeInTheDocument();
    view.unmount();
    mockApi({ ...ME, "GET /process-runs/r1": () => ({ json: RUN }), "GET /process-runs/r1/taint": () => ({ status: 500, json: { error: { code: "internal", message: "Błąd serwera.", issues: [] } } }) });
    renderApp(<App />, { route: "/runs/r1" });
    expect(await screen.findByText(/Nie udało się wczytać obserwacji pochodzenia/)).toBeVisible();
  });

  it("raport otwiera się z listy przebiegów, grupuje wywołania i zmienia okres", async () => {
    const chat: ForeignGroup = { ...GROUP, id: "f2", process_id: null, process_name: null, process_run_id: null, step_title: null, via: "cli", tool: "Bash", title: "Bash", service_name: "", argument: "command", kind: "command", value: "ls", sources: [{ kind: "nowe", name: "" }], confirmed: false };
    const calls = mockApi({ ...ME, "GET /process-runs": () => ({ json: { items: [], total: 0 } }), "GET /processes": () => ({ json: { items: [] } }), "GET /immunity/report": () => ({ json: { items: [GROUP, chat], total: 2, days: 30 } }) });
    renderApp(<App />, { route: "/runs" });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("link", { name: "Obce dane" }));
    const [first, second] = within(await screen.findByRole("list", { name: TITLE })).getAllByRole("listitem");
    expect(first).toHaveTextContent(/Zwroty · Wyślij odpowiedź.*Wywołania: 7, przebiegi: 5/);
    expect(within(first!).getByRole("link", { name: "Ostatni przebieg" })).toHaveAttribute("href", "/runs/r1");
    expect(second).toHaveTextContent(/Poza procesem.*polecenie.*Skąd: inne/);
    await user.click(screen.getByRole("radio", { name: "90 dni" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("/immunity/report?days=90"))).toBe(true));
  });

  it("pusty raport mówi, że nic nie znaleziono", async () => {
    mockApi({ ...ME, "GET /immunity/report": () => ({ json: { items: [], total: 0, days: 30 } }) });
    renderApp(<App />, { route: "/runs/foreign" });
    expect(await screen.findByText(/żadna obca wartość nie sterowała/)).toBeVisible();
  });

  it("wstrzymane wywołanie rozmowy rozstrzyga się w raporcie, a zadanie w przebiegu", async () => {
    const hold = { id: "h1", process_run_id: null, step_id: null, task_id: null, service_name: "Poczta", title: "Wyślij wiadomość", arguments: [{ argument: "body.to", value: "obcy@example.com", sources: [{ kind: "mail", name: "" }] }], created_at: "2026-12-27T10:00:00Z" };
    const inTask = { ...hold, id: "h2", process_run_id: "r1", task_id: "t1", title: "Zmień konto" };
    const calls = mockApi({ ...ME, "GET /immunity/report": () => ({ json: { items: [], total: 0, days: 30 } }), "GET /immunity/holds": () => ({ json: { items: [hold, inTask], total: 2 } }), "POST /immunity/holds/h1": () => ({ json: hold }) });
    renderApp(<App />, { route: "/runs/foreign" });
    const [first, second] = within(await screen.findByRole("list", { name: "Wstrzymane wywołania" })).getAllByRole("listitem");
    expect(within(second!).getByRole("link")).toHaveAttribute("href", "/runs/r1");
    expect(within(second!).queryByRole("button")).not.toBeInTheDocument();
    await userEvent.setup().click(within(first!).getByRole("button", { name: "Zezwól" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ approve: true }));
  });

  it("prośba o usunięcie ma „Usuń” i „Anuluj” i pokazuje, co się stało", async () => {
    const hold = { id: "h3", kind: "delete", status: "pending", process_run_id: null, step_id: null, task_id: null, service_name: "", title: "skill „Raporty”", arguments: [{ argument: "rzecz", value: "skill „Raporty”", sources: [] }], created_at: "2026-12-30T10:00:00Z" };
    let done = false;
    const calls = mockApi({
      ...ME,
      "GET /immunity/report": () => ({ json: { items: [], total: 0, days: 30 } }),
      "GET /immunity/holds": () => ({ json: done ? { items: [], total: 0 } : { items: [hold], total: 1 } }),
      "POST /immunity/holds/h3": () => ((done = true), { json: { ...hold, status: "done", outcome: "Usunięte." } }),
    });
    renderApp(<App />, { route: "/runs/foreign" });
    const list = await screen.findByRole("list", { name: "Wstrzymane wywołania" });
    expect(within(list).getByRole("button", { name: "Anuluj" })).toBeVisible();
    await userEvent.setup().click(within(list).getByRole("button", { name: "Usuń" }));
    expect(await screen.findByText("skill „Raporty”: Usunięte.")).toBeVisible();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ approve: true });
  });
});
