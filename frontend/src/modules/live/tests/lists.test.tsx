// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const sse = (items: unknown[]) => items.map((i) => `data: ${JSON.stringify(i)}\n\n`).join("");
const snapshot = (status: string) => ({ kind: "snapshot", t: "", runs: [{ run_id: "r1", agent_id: "a1", agent_name: "Analityk", avatar: { color: "teal" }, parent_run_id: null, conversation_id: null, status, t: "" }], slots: { used: 1, limit: 3 }, queued: 0, last_hour: { runs: 1, failed: 0, avg_ms: null, cost_usd: 0 } });
const finished = { kind: "run.finished", t: "", run_id: "r1", agent_id: "a1", agent_name: "Analityk", status: "succeeded" };
const QUEUE = { limit: 3, running: [], queued: [], running_total: 0, queued_total: 0 };
const AGENT = { id: "a1", name: "Analityk", role: "Analityk biznesowy", avatar: { color: "teal", variant: 1 }, model: null, skill_count: 0, knowledge_count: 0, tool_count: 0, memory_mode: "remember", children_count: 0, descendants_count: 0, composite: false, parent_id: null, visibility: "private", version: 1, updated_at: "" };

describe("Listy na żywo", () => {
  it("dziennik odświeża się po zdarzeniu ze strumienia, bez czekania na odpytywanie", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /runs/queue": () => ({ json: QUEUE }),
      "GET /runs/activity": () => ({ json: { items: [], total: 0 } }),
      "GET /live/stream": () => ({ text: sse([snapshot("running"), finished]) }),
    });
    renderApp(<App />, { route: "/log" });
    await waitFor(() => expect(calls.filter((c) => c.path === "/runs/queue").length).toBeGreaterThanOrEqual(2), { timeout: 2500 });
  });

  it("przy braku strumienia lista zostaje przy odpytywaniu (jedno zapytanie na start, bez zdarzeń)", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /runs/queue": () => ({ json: QUEUE }),
      "GET /runs/activity": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/log" });
    await screen.findByText("Zajęte miejsca: 0 z 3");
    await new Promise((r) => setTimeout(r, 900));
    expect(calls.filter((c) => c.path === "/runs/queue")).toHaveLength(1);
  });

  it("karta agenta pokazuje znacznik „Pracuje”, gdy agent ma trwające uruchomienie", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [AGENT], total: 1 } }),
      "GET /live/stream": () => ({ text: sse([snapshot("running")]) }),
    });
    renderApp(<App />, { route: "/agents" });
    expect(await screen.findByText("Pracuje")).toBeInTheDocument();
  });

  it("karta agenta bez uruchomień nie ma znacznika", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [AGENT], total: 1 } }),
      "GET /live/stream": () => ({ text: sse([snapshot("queued")]) }),
    });
    renderApp(<App />, { route: "/agents" });
    await screen.findByText("Analityk");
    await new Promise((r) => setTimeout(r, 300));
    expect(screen.queryByText("Pracuje")).not.toBeInTheDocument();
  });
});
