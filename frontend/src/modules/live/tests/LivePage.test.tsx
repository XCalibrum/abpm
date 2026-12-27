// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { LiveBoard } from "../LivePage";

const run = (id: string, agent: string, status: string) => ({ run_id: id, agent_id: agent, agent_name: agent === "a1" ? "Analityk" : "Księgowy", avatar: { color: "teal" }, parent_run_id: null, conversation_id: null, status, t: "2026-11-25T10:00:00Z" });
const SNAPSHOT = { kind: "snapshot", t: "2026-11-25T10:00:00Z", runs: [run("r1", "a1", "running"), run("r2", "a2", "running"), run("r3", "a1", "queued")], slots: { used: 2, limit: 3 }, queued: 1, last_hour: { runs: 7, failed: 2, avg_ms: 4200, cost_usd: 0.35 } };
const EVENTS = [
  { kind: "run.tool_use", t: "", run_id: "r1", agent_id: "a1", agent_name: "Analityk", tool: "jira__get_issue" },
  { kind: "run.tool_result", t: "", run_id: "r1", agent_id: "a1", agent_name: "Analityk", ok: false },
  { kind: "run.finished", t: "", run_id: "r2", agent_id: "a2", agent_name: "Księgowy", status: "succeeded" },
];
const sse = (items: unknown[]) => items.map((i) => `data: ${JSON.stringify(i)}\n\n`).join("");

describe("Zatoka", () => {
  it("liczniki z migawki: sloty, kolejka, ostatnia godzina i stan połączenia", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [] } }),
      "GET /live/stream": () => ({ text: sse([SNAPSHOT]) }),
    });
    renderApp(<LiveBoard />, { route: "/live" });
    const bar = await screen.findByTestId("live-counters");
    await waitFor(() => expect(within(bar).getByText("Zajęte miejsca: 2 z 3", { selector: "span:not([aria-label])" })).toBeInTheDocument());
    expect(within(bar).getByText("W kolejce: 1")).toBeInTheDocument();
    expect(bar).toHaveTextContent("Ostatnia godzina: 7 uruchomień, 2 błędów");
    expect(bar).toHaveTextContent("średnio 4.2 s");
  });

  it("ośmiornica w Zatoce ma wygląd ustawiony dla wykonawcy agenta", async () => {
    const agent = (id: string, runtime: string) => ({ id, runtime, name: id, role: "", avatar: { color: "teal", variant: 0 }, model: null, skill_count: 0, knowledge_count: 0, tool_count: 0, memory_mode: "remember" });
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [agent("a1", "copilot-cli"), agent("a2", "claude-cli")] } }),
      "GET /settings": () => ({ json: { items: [{ key: "ui.octopus.copilot-cli.accessory", value: "hat" }, { key: "ui.octopus.copilot-cli.eyes", value: "star" }] } }),
      "GET /live/stream": () => ({ text: sse([SNAPSHOT]) }),
    });
    // jsdom nie ma układu: scena dostaje rozmiar, żeby ośmiornice trafiły na pierwszy plan
    const size = (prop: "clientWidth" | "clientHeight", value: number) => vi.spyOn(HTMLElement.prototype, prop, "get").mockReturnValue(value);
    const spies = [size("clientWidth", 900), size("clientHeight", 500)];
    try {
      renderApp(<LiveBoard />, { route: "/live" });
      await waitFor(() => expect(document.querySelectorAll("[data-testid='sea-octo'][data-accessory='hat'][data-eyes='star']")).toHaveLength(1), { timeout: 3000 });
      expect(document.querySelectorAll("[data-testid='sea-octo'][data-accessory]")).toHaveLength(1);
    } finally {
      spies.forEach((s) => s.mockRestore());
    }
  });

  it("agentów pobiera stronami do końca", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": (_body, _init, url) => ({ json: { items: [{ id: String(url).includes("offset=0") ? "a1" : "a2", runtime: "claude-cli", avatar: { color: "teal", variant: 0 } }], total: 2 } }),
      "GET /live/stream": () => ({ text: sse([SNAPSHOT]) }),
    });
    renderApp(<LiveBoard />, { route: "/live" });
    await waitFor(() => expect(calls.filter((c) => c.path.startsWith("/agents?")).map((c) => c.path)).toEqual(["/agents?limit=200&offset=0", "/agents?limit=200&offset=1"]));
  });

  it("sztuczna bitwa włącza się przyciskiem i wraca do prawdziwych danych", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [] } }),
      "GET /live/stream": () => ({ text: sse([SNAPSHOT]) }),
    });
    renderApp(<LiveBoard />, { route: "/log?view=sea" });
    const bar = await screen.findByTestId("live-counters");
    await waitFor(() => expect(within(bar).getByText("W kolejce: 1")).toBeInTheDocument());
    await userEvent.click(within(bar).getByRole("button", { name: "Sztuczna bitwa" }));
    await waitFor(() => expect(bar).toHaveTextContent("Zajęte miejsca: 13 z 26"), { timeout: 3000 });
    expect(bar).toHaveTextContent("Tryb demonstracyjny");
    await userEvent.click(within(bar).getByRole("button", { name: "Zakończ bitwę" }));
    await waitFor(() => expect(bar).toHaveTextContent("Zajęte miejsca: 2 z 3"), { timeout: 3000 });
    expect(bar).not.toHaveTextContent("Tryb demonstracyjny");
  });

  it("przy odmowie serwera pokazuje przyczynę i przycisk ponownego połączenia", async () => {
    let calls = 0;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [] } }),
      "GET /live/stream": () => (calls++ === 0 ? { status: 403, json: { error: { code: "forbidden" } } } : { text: sse([SNAPSHOT]) }),
    });
    renderApp(<LiveBoard />, { route: "/live" });
    const badge = await screen.findByTestId("live-connection");
    await waitFor(() => expect(badge).toHaveTextContent("Serwer odmówił (kod 403)."));
    expect(badge).toHaveTextContent("próba 1");
    await userEvent.click(within(badge).getByRole("button", { name: "Połącz ponownie" }));
    await waitFor(() => expect(calls).toBe(2));
    await waitFor(() => expect(within(screen.getByTestId("live-counters")).getByText("W kolejce: 1")).toBeInTheDocument());
  });

  it("dziennik pokazuje kto, co i wynik, bez żadnej treści", async () => {
    const secret = "TAJNA_TRESC_ROZMOWY";
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [] } }),
      "GET /live/stream": () => ({ text: sse([SNAPSHOT, ...EVENTS.map((e) => ({ ...e, prompt: secret, result_text: secret }))]) }),
    });
    const { container } = renderApp(<LiveBoard />, { route: "/live" });
    await userEvent.click(await screen.findByText("Ostatnie zdarzenia"));
    const log = await screen.findByTestId("live-log");
    await waitFor(() => expect(log).toHaveTextContent("Analityk: narzędzie jira__get_issue"), { timeout: 3000 });
    expect(log).toHaveTextContent("Analityk: błąd narzędzia");
    expect(log).toHaveTextContent("Księgowy: koniec, sukces");
    expect(container.textContent).not.toContain(secret);
  });
});
