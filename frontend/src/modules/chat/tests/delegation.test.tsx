// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { ConversationDetail, RunItem } from "../chatApi";
import { DelegationList, type Delegation } from "../Delegations";
import { toolsFrom } from "../runParts";

const AGENT = { id: "a1", name: "Szef", role: "", avatar: { color: "teal", variant: 1 }, model: null, skills: [], tool_count: 0, memory_mode: "remember", version: 1, updated_at: "", spec: {}, resolved_tools: [], resolved_mcp: [] };
const RUN: RunItem = { id: "r1", agent_id: "a1", conversation_id: "c1", status: "succeeded", prompt: "Zrób raport", result_text: "Raport gotowy.", error: null, model: null, runtime_version: null, cost_usd: null, num_turns: null, created_at: "2026-12-27T10:00:00Z", started_at: null, finished_at: null, attachments: [] };
const CONV: ConversationDetail = { id: "c1", agent_id: "a1", title: "Raport kwartalny", favorite: false, created_at: "", updated_at: "", messages: [RUN], pending_attachments: [] };

const item = (over: Partial<Delegation>): Delegation => ({ id: "k1", parent_run_id: "r1", conversation_id: null, agent_id: "a2", agent_name: "Analityk", agent_color: "blue", status: "succeeded", task: "Policz sprzedaż", result: "Sprzedaż: 10", error: null, cost_usd: 0.01, num_turns: 2, ...over });
const ROOT = item({ id: "r1", parent_run_id: null, conversation_id: "c1", agent_id: "a1", agent_name: "Szef", task: "Zrób raport" });
const K1 = item({});
const K2 = item({ id: "k2", agent_id: "a3", agent_name: "Tłumacz", status: "failed", task: "Przetłumacz", error: "Brak modelu" });
const G1 = item({ id: "g1", parent_run_id: "k1", agent_id: "a4", agent_name: "Księgowy", task: "Sprawdź faktury", result: "Faktury zgodne" });

const delegated = (i: Delegation, status: string, seq: number) => ({ seq, kind: "delegation", data: { child_run_id: i.id, agent_id: i.agent_id, agent_name: i.agent_name, task: i.task, status } });
const EVENTS = [
  { seq: 1, kind: "tool_use", data: { id: "t1", name: "mcp__abpm__delegate_to_agent", input: {} } },
  delegated(K1, "running", 2),
  delegated(K1, "succeeded", 3),
  { seq: 4, kind: "tool_result", data: { tool_use_id: "t1", is_error: false, text: "" } },
  delegated(K2, "running", 5),
  delegated(K2, "failed", 6),
];
const sse = (events: object[]) => events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join("");

function api(extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /agents/a1": () => ({ json: AGENT }),
    "GET /agents/a1/conversations": () => ({ json: { items: [] } }),
    "GET /mcp/tools": () => ({ json: { items: [], builtins: [], server_url: "" } }),
    "GET /conversations/c1": () => ({ json: CONV }),
    "GET /runs/r1": () => ({ json: { ...RUN, events: EVENTS } }),
    "GET /runs/r1/artifacts": () => ({ json: { items: [] } }),
    "GET /runs/r1/delegations": () => ({ json: { items: [K1, K2] } }),
    "GET /runs/k1/delegation": () => ({ json: { run: K1, trail: [ROOT] } }),
    "GET /runs/k1/artifacts": () => ({ json: { items: [] } }),
    "GET /runs/k1/delegations": () => ({ json: { items: [G1] } }),
    "GET /runs/k1/stream": () => ({
      text: sse([
        { seq: 1, kind: "text", data: { text: "Liczę sprzedaż." } },
        { seq: 2, kind: "tool_use", data: { id: "u1", name: "Read", input: {} } },
        { seq: 3, kind: "tool_result", data: { tool_use_id: "u1", is_error: false, text: "" } },
        delegated(G1, "running", 4),
        delegated(G1, "succeeded", 5),
        { seq: 6, kind: "text", data: { text: "Sprzedaż: 10" } },
        { kind: "status", data: { status: "succeeded", error: null } },
      ]),
    }),
    "GET /runs/g1/delegation": () => ({ json: { run: G1, trail: [ROOT, K1] } }),
    "GET /runs/g1/artifacts": () => ({ json: { items: [] } }),
    "GET /runs/g1/stream": () => ({ text: sse([{ seq: 1, kind: "text", data: { text: "Faktury zgodne" } }, { kind: "status", data: { status: "succeeded" } }]) }),
    ...extra,
  });
}

describe("Zlecenia dla sub-agentów w czacie", () => {
  it("rozmowa pokazuje kilka zleceń ze stanem, podczat przebieg z zagnieżdżonym zleceniem, bez pola do pisania", async () => {
    api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    const list = await screen.findByRole("list", { name: "Zlecenia dla sub-agentów" });
    expect(await within(list).findByRole("link", { name: "Pokaż przebieg: Analityk" })).toHaveAttribute("href", "/agents/a1/chat/c1/sub/k1");
    expect(list).toHaveTextContent("Zlecił robotę agentowi Analityk");
    expect(list).toHaveTextContent("Zlecił robotę agentowi Tłumacz");
    expect(list).toHaveTextContent("Policz sprzedaż");
    expect(list).toHaveTextContent("Zakończone");
    expect(list).toHaveTextContent("Nieudane");
    expect(list).toHaveTextContent("Brak modelu");

    await user.click(within(list).getByRole("link", { name: "Pokaż przebieg: Analityk" }));
    expect(await screen.findByRole("region", { name: "Polecenie" })).toHaveTextContent("Polecenie od agenta Szef");
    expect(await screen.findByText("Liczę sprzedaż.")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Użyte narzędzia" })).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Wynik" })).toHaveTextContent("Sprzedaż: 10");
    expect(screen.getAllByText("Sprzedaż: 10")).toHaveLength(1);
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();

    await user.click(await screen.findByRole("link", { name: "Pokaż przebieg: Księgowy" }));
    expect(await screen.findByRole("region", { name: "Wynik" })).toHaveTextContent("Faktury zgodne");
    const crumbs = screen.getByRole("navigation", { name: "Ścieżka" });
    expect(within(crumbs).getByRole("link", { name: "Raport kwartalny" })).toHaveAttribute("href", "/agents/a1/chat/c1");
    expect(within(crumbs).getByRole("link", { name: "Analityk" })).toHaveAttribute("href", "/agents/a1/chat/c1/sub/k1");
  });

  it("zlecenie z innej rozmowy nie pokazuje się pod tym adresem", async () => {
    api({ "GET /runs/k1/delegation": () => ({ json: { run: K1, trail: [{ ...ROOT, conversation_id: "inna" }] } }) });
    renderApp(<App />, { route: "/agents/a1/chat/c1/sub/k1" });
    expect(await screen.findByRole("alert")).toHaveTextContent("nie należy do tej rozmowy");
    expect(screen.queryByRole("region", { name: "Polecenie" })).not.toBeInTheDocument();
  });

  it("poza ekranem rozmowy (asystent, czat na stronie) przebieg rozwija się w miejscu, a świeże zlecenie trwa", async () => {
    api({ "GET /runs/r1/delegations": () => ({ json: { items: [{ ...K1, status: "queued" }] } }) });
    const user = userEvent.setup();
    render(<DelegationList runId="r1" events={[{ kind: "delegation", data: { child_run_id: "k1", agent_name: "Analityk", status: "running" } }]} labels={{}} />);
    const open = await screen.findByRole("button", { name: "Pokaż przebieg: Analityk" });
    expect(screen.getByText("Trwa")).toBeInTheDocument();
    await user.click(open);
    expect(await screen.findByText("Liczę sprzedaż.")).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Wynik" })).toHaveTextContent("Sprzedaż: 10");
  });

  it("wywołanie delegacji nie dubluje wpisu zlecenia, a odmowa zostaje na liście narzędzi", () => {
    const use = (id: string) => ({ kind: "tool_use" as const, data: { id, name: "mcp__abpm__delegate_to_agent" } });
    const result = (id: string, error: boolean) => ({ kind: "tool_result" as const, data: { tool_use_id: id, is_error: error } });
    const events = [use("t1"), { kind: "delegation" as const, data: { child_run_id: "k1", status: "failed" } }, result("t1", true), use("t2"), result("t2", true)];
    expect(toolsFrom(events).map((u) => u.id)).toEqual(["t2"]);
  });
});
