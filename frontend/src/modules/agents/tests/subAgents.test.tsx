// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { AgentDetail, AgentSpec } from "../agentsApi";

const spec = (name: string, extra: Partial<AgentSpec> = {}): AgentSpec => ({
  name,
  role: "",
  description: "",
  avatar: { color: "teal", variant: 0 },
  runtime: "claude-cli",
  model: null,
  skills: [],
  rules: [],
  memory_mode: "remember",
  anonymize: false,
  output_template: "",
  sub_agents: [],
  ...extra,
});

const detail = (id: string, name: string, extra: Partial<AgentSpec> = {}, more: Partial<AgentDetail> = {}): AgentDetail => ({
  id,
  parent_id: null,
  children_count: 0,
  descendants_count: 0,
  composite: false,
  parent_name: null,
  overrides: {},
  overridden_fields: [],
  inherited_fields: [],
  name,
  role: "",
  avatar: { color: "teal", variant: 0 },
  model: null,
  skill_count: 0,
  knowledge_count: 0,
  tool_count: 0,
  memory_mode: "remember",
  version: 1,
  updated_at: "",
  spec: spec(name, extra),
  effective_tools: [],
  effective_mcp: [],
  effective_knowledge: [],
  resolved_skills: [],
  ...more,
});

const activity = (running: number) => ({ json: { running, queued: 0, last_hour: 0, last_day: 0, avg_ms: null, limit: 2 } });
const base = (extra: Record<string, Handler> = {}) => ({
  "GET /me": () => ({ json: ADMIN }),
  "GET /settings": () => ({ json: { items: [] } }),
  "GET /models": () => ({ json: { items: [], total: 0, problem: null } }),
  "GET /agents/a1/prompt": () => ({ json: { prompt: "" } }),
  "GET /skills": () => ({ json: { items: [] } }),
  "GET /mcp/servers": () => ({ json: { items: [] } }),
  ...extra,
});

describe("Sub-agenci", () => {
  it("karta Sub-agenci: wybór zapisuje referencję, wskazówka zapisuje się przy sub-agencie", async () => {
    let current = detail("a1", "Szef");
    const calls = mockApi(
      base({
        "GET /agents/a1": () => ({ json: current }),
        "GET /agents/a1/activity": () => activity(0),
        "GET /agents": () => ({ json: { items: [detail("b1", "Pracownik", {}, { role: "Analityk" })] } }),
        "PUT /agents/a1": (body) => {
          const s = body as AgentSpec;
          current = { ...current, spec: s, resolved_sub_agents: (s.sub_agents ?? []).map((r) => ({ agent_id: r.agent_id, name: "Pracownik", role: "Analityk", hint: r.hint, missing: false })) };
          return { json: current };
        },
      }),
    );
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const card = await screen.findByRole("region", { name: "Sub-agenci" });
    expect(within(card).getByRole("link", { name: "Nowy agent" })).toHaveAttribute("href", "/agents/new");
    await user.click(await within(card).findByRole("button", { name: "Dodaj…" }));
    await user.click(await within(await screen.findByRole("dialog")).findByRole("switch", { name: /^Pracownik · Analityk/ }));
    await user.keyboard("{Escape}");
    const put = () => calls.filter((c) => c.method === "PUT").at(-1)?.body as AgentSpec;
    await waitFor(() => expect(put()?.sub_agents).toEqual([{ agent_id: "b1", hint: "" }]));
    const hint = await within(card).findByLabelText("Kiedy zlecać");
    await user.type(hint, "Gdy trzeba policzyć{Tab}");
    await waitFor(() => expect(put()?.sub_agents).toEqual([{ agent_id: "b1", hint: "Gdy trzeba policzyć" }]));
  });

  it("wskazówka: AI proponuje treść na podstawie ustawień sub-agenta", async () => {
    let current = detail("a1", "Szef", { sub_agents: [{ agent_id: "b1", hint: "" }] }, { resolved_sub_agents: [{ agent_id: "b1", name: "Pracownik", role: "Analityk", hint: "", missing: false }] });
    const calls = mockApi(
      base({
        "GET /agents/a1": () => ({ json: current }),
        "GET /agents/a1/activity": () => activity(0),
        "GET /agents/b1": () => ({ json: detail("b1", "Pracownik", { goal: "Liczy faktury" }) }),
        "POST /forms/assist-text": () => ({ json: { text: "- gdy trzeba policzyć faktury" } }),
        "PUT /agents/a1": (body) => {
          current = { ...current, spec: body as AgentSpec };
          return { json: current };
        },
      }),
    );
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const card = await screen.findByRole("region", { name: "Sub-agenci" });
    await user.click(await within(card).findByRole("button", { name: "Asystent AI: Kiedy zlecać" }));
    await user.click(await within(await screen.findByRole("dialog")).findByRole("button", { name: "Zaproponuj na podstawie ustawień sub-agenta" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/forms/assist-text"))).toBe(true));
    const sent = calls.find((c) => c.path.endsWith("/forms/assist-text"))?.body as { context: string; format: string };
    expect(sent.format).toBe("markdown");
    expect(sent.context).toContain("Liczy faktury");
    await waitFor(() => expect((calls.filter((c) => c.method === "PUT").at(-1)?.body as AgentSpec | undefined)?.sub_agents?.[0]?.hint).toBe("- gdy trzeba policzyć faktury"));
  });

  it("lista agentów: przycisk Dodaj otwiera podwidok z breadcrumbem, szukaniem po nazwie, roli i modelu oraz limitem", async () => {
    const many = Array.from({ length: 12 }, (_, i) => detail(`b${i}`, `Agent ${i}`, {}, { role: i === 7 ? "Księgowy" : "Analityk", model: i === 3 ? "opus" : null }));
    let current = detail("a1", "Szef");
    const calls = mockApi(
      base({
        "GET /agents/a1": () => ({ json: current }),
        "GET /agents/a1/activity": () => activity(0),
        // szukanie po nazwie, roli i modelu robi serwer (``text``), a sam agent jest wykluczony
        "GET /agents": (_body, _init, url) => {
          const q = url.searchParams.get("text")?.toLowerCase() ?? "";
          const items = [current, ...many].filter((a) => a.id !== url.searchParams.get("exclude") && `${a.name} ${a.role} ${a.model ?? ""}`.toLowerCase().includes(q));
          return { json: { items, total: items.length } };
        },
        "PUT /agents/a1": (body) => {
          current = { ...current, spec: body as AgentSpec };
          return { json: current };
        },
      }),
    );
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const card = await screen.findByRole("region", { name: "Sub-agenci" });
    expect(within(card).queryByRole("switch")).toBeNull();
    expect(await within(card).findByText("Wybrano 0 z 10")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Dodaj…" }));
    const view = await screen.findByRole("dialog");
    expect(within(view).getByRole("navigation", { name: "Ścieżka" })).toHaveTextContent(/Agenci.*Szef.*Wybierz agentów/);
    expect(within(view).queryByRole("switch", { name: /^Szef/ })).toBeNull(); // nie wybiera sam siebie
    await user.type(within(view).getByLabelText("Szukaj agenta"), "księg");
    await waitFor(() => expect(within(view).getAllByRole("switch")).toHaveLength(1));
    expect(within(view).getAllByRole("switch").map((s) => s.getAttribute("aria-label") ?? s.textContent)).toHaveLength(1);
    await user.click(within(view).getByRole("switch", { name: /Agent 7/ }));
    await user.clear(within(view).getByLabelText("Szukaj agenta"));
    await user.type(within(view).getByLabelText("Szukaj agenta"), "opus");
    await user.click(await within(view).findByRole("switch", { name: /Agent 3/ }));
    await waitFor(() => expect((calls.filter((c) => c.method === "PUT").at(-1)?.body as AgentSpec).sub_agents?.map((r) => r.agent_id)).toEqual(["b7", "b3"]));
  });

  it("małe ośmiorniczki: po jednej na sub-agenta, spokojna albo pracująca, dziedzice mniejsi, nadmiar jako licznik", async () => {
    const chain = (id: string, next: string | null) => detail(id, id.toUpperCase(), { sub_agents: next ? [{ agent_id: next, hint: "" }] : [] });
    const byId: Record<string, AgentDetail> = {
      a1: detail("a1", "Szef", { sub_agents: [{ agent_id: "b1", hint: "" }, { agent_id: "c1", hint: "" }] }),
      b1: chain("b1", "d1"),
      c1: chain("c1", null),
      d1: chain("d1", "e1"),
      e1: chain("e1", "f1"),
      f1: chain("f1", null),
    };
    mockApi(
      base({
        ...Object.fromEntries(Object.keys(byId).map((id) => [`GET /agents/${id}`, () => ({ json: byId[id] })])),
        "GET /agents/a1/activity": () => activity(0),
        "GET /agents/b1/activity": () => activity(1),
        "GET /agents/c1/activity": () => activity(0),
        "GET /agents/d1/activity": () => activity(0),
        "GET /agents/e1/activity": () => activity(0),
        "GET /agents": () => ({ json: { items: [] } }),
      }),
    );
    renderApp(<App />, { route: "/agents/a1" });
    const fleet = await screen.findByTestId("sub-agent-fleet");
    await waitFor(() => expect(fleet.querySelectorAll('li[data-level="0"]')).toHaveLength(2));
    await waitFor(() => expect(fleet.querySelector('li[data-level="0"][data-state="working"]')).not.toBeNull());
    expect(fleet.querySelectorAll('li[data-level="0"][data-state="idle"]')).toHaveLength(1);
    // B → D → E: trzy poziomy, dalej (F) tylko licznik „+1”
    await waitFor(() => expect(fleet.querySelectorAll('li[data-level="2"]')).toHaveLength(1));
    expect(fleet.querySelectorAll('li[data-level="3"]')).toHaveLength(0);
    expect(within(fleet).getByTestId("fleet-more")).toHaveTextContent("+1");
  });

  it("kafelek agenta używanego jako sub-agent ma ikonkę z nazwami agentów nadrzędnych", async () => {
    mockApi(
      base({
        "GET /agents": () => ({ json: { items: [detail("b1", "Pracownik", {}, { used_by_agents: [{ id: "a1", name: "Szef" }] })] } }),
        "GET /agents/b1/activity": () => activity(0),
      }),
    );
    renderApp(<App />, { route: "/agents" });
    expect(await screen.findByLabelText("Używany jako sub-agent przez: Szef")).toBeInTheDocument();
  });
});

describe("Dane z XBPM", () => {
  it("skill: przełącznik włącza dane z XBPM, wybrane obiekty zapisują się w skillu", async () => {
    const calls = mockApi(
      base({
        "GET /objects?limit=6": () => ({ json: { items: [{ id: "o1", name: "Klient" }, { id: "o2", name: "Zamówienie" }], total: 2 } }),
        "GET /objects?limit=200": () => ({ json: { items: [{ id: "o1", name: "Klient" }, { id: "o2", name: "Zamówienie" }], total: 2 } }),
        "GET /knowledge": () => ({ json: { items: [], total: 0 } }),
        "GET /mcp/servers": () => ({ json: { items: [], total: 0 } }),
        "POST /skills": () => ({ status: 201, json: { id: "k1", name: "Dane" } }),
      }),
    );
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills/new" });
    const card = await screen.findByRole("region", { name: "Dane obiektów" });
    await user.click(within(card).getByRole("switch", { name: "Agent szuka w danych obiektów" }));
    await user.click(within(card).getByRole("radio", { name: "Wybrane obiekty" }));
    await user.click(await within(card).findByRole("switch", { name: /Klient/ }));
    await user.type(screen.getByLabelText(/Nazwa skilla/), "Dane");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect((calls.find((c) => c.method === "POST")?.body as { abpm_data: unknown })?.abpm_data).toEqual({ enabled: true, objects: ["o1"] }));
  });

  it("agent nie ma karty Dane z XBPM", async () => {
    mockApi(base({ "GET /agents/a1": () => ({ json: detail("a1", "Szef") }), "GET /agents/a1/activity": () => activity(0), "GET /agents?limit=200": () => ({ json: { items: [] } }) }));
    renderApp(<App />, { route: "/agents/a1" });
    await screen.findByRole("region", { name: "Sub-agenci" });
    expect(screen.queryByRole("region", { name: "Dane z XBPM" })).not.toBeInTheDocument();
  });
});
