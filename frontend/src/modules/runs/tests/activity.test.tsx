// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { linkOf } from "../ActivityPage";
import { formatWait } from "../runsFormat";

const QUEUE = {
  limit: 4,
  running: [{ id: "q1", agent_id: "a1", agent_name: "Analityk", status: "running", waiting_ms: 4000, position: null, model: "sonnet", runtime: "claude-cli", kind: "process", context_ref: "r9", conversation_id: null }],
  queued: [{ id: "q2", agent_id: "a2", agent_name: "Pisarz", status: "queued", waiting_ms: 9000, position: 1, model: null, runtime: "openai-compatible", kind: "chat", context_ref: null, conversation_id: "c7" }],
  running_total: 1,
  queued_total: 1,
};
const FEED = {
  total: 3,
  items: [
    { id: "x1", source: "call", kind: "text_assist", status: "succeeded", agent_id: null, agent_name: null, runtime: "claude-cli", model: null, created_at: "2026-12-02T10:00:00Z", finished_at: null, duration_ms: 900, cost_usd: null, error: null, context_ref: null, conversation_id: null },
    { id: "x2", source: "run", kind: "process", status: "failed", agent_id: "a1", agent_name: "Analityk", runtime: "claude-cli", model: "sonnet", created_at: "2026-12-02T09:00:00Z", finished_at: null, duration_ms: 65000, cost_usd: 0.1234, error: "Limit czasu", context_ref: "r5", conversation_id: null },
    { id: "x3", source: "run", kind: "chat", status: "succeeded", agent_id: "a2", agent_name: "Pisarz", runtime: "openai-compatible", model: null, created_at: "2026-12-02T08:00:00Z", finished_at: null, duration_ms: 3000, cost_usd: null, error: null, context_ref: null, conversation_id: "c3" },
  ],
};

function api() {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /runs/queue": () => ({ json: QUEUE }),
    "GET /runs/activity?limit=50&offset=0": () => ({ json: FEED }),
    "GET /runs/activity?limit=50&offset=0&kind=process%2Cprocess_ai": () => ({ json: { total: 1, items: [FEED.items[1]] } }),
    "GET /runs/activity?limit=50&offset=0&status=failed": () => ({ json: { total: 1, items: [FEED.items[1]] } }),
  });
}

describe("Dziennik na żywo", () => {
  it("pokazuje bieżącą pracę z miejscami w puli i historię wszystkich rodzajów zadań AI", async () => {
    api();
    renderApp(<App />, { route: "/log" });
    expect(await screen.findByText("Zajęte miejsca: 1 z 4")).toBeInTheDocument();
    const now = screen.getByRole("region", { name: "Teraz" });
    expect(within(now).getByText("Analityk")).toBeInTheDocument();
    expect(within(now).getByText("Pisarz")).toBeInTheDocument();
    const history = await screen.findByRole("list", { name: "Historia" });
    const rows = within(history).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("Pomoc przy tekście");
    expect(rows[0]).toHaveTextContent("Claude CLI");
    expect(rows[1]).toHaveTextContent("Limit czasu");
    expect(rows[1]).toHaveTextContent("trwało 1 min 05 s");
    expect(rows[1]).toHaveTextContent("koszt 0.12 USD");
    expect(rows[2]).toHaveTextContent("API zgodne z OpenAI");
  });

  it("zadania w toku i w kolejce mają w historii nazwę stanu, nie klucz tłumaczenia", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /runs/queue": () => ({ json: QUEUE }),
      "GET /runs/activity?limit=50&offset=0": () => ({
        json: { total: 2, items: [{ ...FEED.items[1], id: "y1", status: "running", error: null }, { ...FEED.items[1], id: "y2", status: "queued", error: null }] },
      }),
    });
    renderApp(<App />, { route: "/log" });
    const history = await screen.findByRole("list", { name: "Historia" });
    const rows = within(history).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("w toku");
    expect(rows[1]).toHaveTextContent("w kolejce");
    expect(history).not.toHaveTextContent("queue.status");
  });

  it("wiersze prowadzą do przebiegu procesu, rozmowy albo agenta", async () => {
    api();
    renderApp(<App />, { route: "/log" });
    const history = await screen.findByRole("list", { name: "Historia" });
    const links = within(history).getAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["/runs/r5", "/agents/a2/chat/c3"]);
    expect(linkOf({ kind: "text_assist", agent_id: null, context_ref: null, conversation_id: null })).toBeNull();
    expect(linkOf({ kind: "process_ai", agent_id: null, context_ref: "r1", conversation_id: null })).toBe("/runs/r1");
  });

  it("filtr rodzaju i wyniku zawęża historię", async () => {
    const user = userEvent.setup();
    const calls = api();
    renderApp(<App />, { route: "/log" });
    await screen.findByRole("list", { name: "Historia" });
    await user.click(screen.getByRole("radio", { name: "Procesy" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/runs/activity?limit=50&offset=0&kind=process%2Cprocess_ai")).toBe(true));
    await user.click(screen.getByRole("radio", { name: "Wszystko" }));
    await user.click(screen.getByRole("button", { name: "Więcej filtrów" }));
    await user.click(screen.getByRole("radio", { name: "Z błędem" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/runs/activity?limit=50&offset=0&status=failed")).toBe(true));
  });

  it("historia jest stronicowana po 50", async () => {
    const user = userEvent.setup();
    const many = Array.from({ length: 50 }, (_, i) => ({ ...FEED.items[0], id: `m${i}` }));
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /runs/queue": () => ({ json: QUEUE }),
      "GET /runs/activity?limit=50&offset=0": () => ({ json: { items: many, total: 53 } }),
      "GET /runs/activity?limit=50&offset=50": () => ({ json: { items: [{ ...FEED.items[1], id: "last" }], total: 53 } }),
    });
    renderApp(<App />, { route: "/log" });
    expect(await screen.findByText("1–50 z 53 · Strona 1 z 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Następne" }));
    expect(await screen.findByText("51–51 z 53 · Strona 2 z 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Następne" })).toBeDisabled();
    await waitFor(() => expect(calls.some((c) => c.path === "/runs/activity?limit=50&offset=50")).toBe(true));
  });

  it("stary adres kolejki prowadzi do dziennika, a Zatoka jest jego widokiem", async () => {
    api();
    renderApp(<App />, { route: "/queue" });
    expect(await screen.findByRole("radiogroup", { name: "Widok dziennika" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Zatoka" })).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Morze" })).not.toBeInTheDocument();
  });

  it("formatuje czas trwania po ludzku", () => {
    expect(formatWait(4000)).toBe("4 s");
    expect(formatWait(3_725_000)).toBe("1 h 02 min");
  });
});
