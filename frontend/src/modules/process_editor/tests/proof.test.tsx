// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import type { ProcessDetail, ProcessSpec, Step } from "../processApi";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(() => installFlowPolyfills());

const specOf = (step: Partial<Step>): ProcessSpec => ({
  name: "Faktury",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [{ id: "s1", pool: "p1", kind: "task", title: "Zestawienie", instructions: "", max_rounds: 3, ...step }],
  edges: [],
  start: "s1",
});
const detail = (spec: ProcessSpec): ProcessDetail => ({ id: "w1", name: spec.name, description: "", pools: [{ id: "p1", name: "Analityk", agent_id: "a1", agent_name: "Analityk", avatar: { color: "teal" as const, variant: 0 }, missing: false }], step_count: 1, ready: false, issue_count: 0, version: 1, published_version: 1, has_unpublished_changes: false, updated_at: "", spec, issues: [] });

const AGENT = {
  id: "a1", name: "Analityk", role: "Analityk", description: "", avatar: { color: "teal", variant: 0 }, model: null, skill_count: 0, knowledge_count: 0, tool_count: 0, memory_mode: "remember", version: 1, updated_at: "",
  spec: { name: "Analityk", role: "Analityk", description: "", goal: "Zestawia faktury.", avatar: { color: "teal", variant: 0 }, runtime: "claude-cli", model: null, skills: [], tools: [], mcp_servers: [], knowledge: [], rules: [], memory_mode: "remember", anonymize: false, output_template: "" },
  resolved_tools: [], resolved_mcp: [], resolved_skills: [], resolved_knowledge: [],
};

const open = (step: Partial<Step>) => {
  const saved: ProcessSpec[] = [];
  mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /agents": () => ({ json: { items: [AGENT] } }),
    "GET /agents/a1": () => ({ json: AGENT }),
    "GET /processes/w1": () => ({ json: detail(specOf(step)) }),
    "PUT /processes/w1": (body) => (saved.push(body as ProcessSpec), { json: detail(body as ProcessSpec) }),
  });
  renderApp(<App />, { route: "/processes/w1/steps/s1" });
  return saved;
};

describe("Pole „Wynik z dowodem”", () => {
  it("jest domyślnie wyłączone, a włączone trafia do kroku", async () => {
    const user = userEvent.setup();
    const saved = open({});
    const option = await screen.findByRole("switch", { name: "Wynik z dowodem" });
    expect(option).not.toBeChecked();
    await user.click(option);
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]?.steps[0]?.proof).toBe(true);
  });

  it("pokazuje zapisaną wartość", async () => {
    open({ proof: true });
    expect(await screen.findByRole("switch", { name: "Wynik z dowodem" })).toBeChecked();
  });

  it("nie pokazuje się w kroku manualnym", async () => {
    open({ kind: "manual" });
    await screen.findByRole("button", { name: "Zapisz" });
    expect(screen.queryByRole("switch", { name: "Wynik z dowodem" })).toBeNull();
  });
});
