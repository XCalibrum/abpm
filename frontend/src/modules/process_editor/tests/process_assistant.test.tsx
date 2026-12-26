// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import { changedSteps } from "../ProcessAssistant";
import type { ProcessDetail, ProcessSpec } from "../processApi";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(installFlowPolyfills);

const SPEC: ProcessSpec = {
  name: "Wnioski",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [
    { id: "s1", pool: "p1", kind: "task", title: "Analiza", instructions: "Oceń", max_rounds: 3 },
    { id: "s2", pool: "p1", kind: "end", title: "Koniec", instructions: "", max_rounds: 3 },
  ],
  edges: [{ id: "e1", source: "s1", target: "s2", kind: "next", condition: "" }],
  start: "s1",
};
const AFTER: ProcessSpec = { ...SPEC, steps: [{ ...SPEC.steps[0]!, title: "Ocena ryzyka" }, SPEC.steps[1]!] };
const PROCESS: ProcessDetail = {
  id: "w1",
  name: "Wnioski",
  description: "",
  pools: [{ id: "p1", name: "Analityk", agent_id: "a1", agent_name: "Analityk", description: "", avatar: { color: "teal", variant: 0 }, missing: false }],
  step_count: 1,
  ready: true,
  issue_count: 0,
  version: 1,
  published_version: 1,
  has_unpublished_changes: false,
  updated_at: "",
  spec: SPEC,
  issues: [],
};
const CONV = { id: "c1", agent_id: "a9", title: "Proces: Wnioski", favorite: false, created_at: "", updated_at: "", pending_attachments: [] };
const RUN = { id: "r1", agent_id: "a9", conversation_id: "c1", prompt: "Zmień nazwę", result_text: null, error: null, model: null, runtime_version: null, cost_usd: null, num_turns: null, created_at: "", started_at: null, finished_at: null };
const AGENT = { agent_id: "a9", name: "Architekt", color: "teal" };

/** Atrapa serwera: agent po otwarciu bramki `release` zmienia szkic i kończy odpowiedź. */
function server(extra: Record<string, Handler> = {}) {
  let current = PROCESS;
  let status: "none" | "running" | "succeeded" = "none";
  let release = () => undefined as void;
  const gate = new Promise<void>((done) => (release = done));
  const conv = () => ({ json: { ...CONV, messages: status === "none" ? [] : [{ ...RUN, status, result_text: status === "succeeded" ? "Gotowe" : null }] } });
  const calls = mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /processes/w1": () => ({ json: current }),
    "PUT /processes/w1": (body) => {
      current = { ...current, spec: body as ProcessSpec };
      return { json: current };
    },
    "GET /processes/w1/assistant": () => ({ json: { agent: AGENT, total: 1, busy: false } }),
    "POST /processes/w1/assistant": conv,
    "GET /conversations/c1": conv,
    "POST /conversations/c1/messages": () => {
      status = "running";
      return { status: 201, json: { ...RUN, status } };
    },
    "GET /runs/r1/stream": async () => {
      await gate;
      current = { ...current, spec: AFTER, has_unpublished_changes: true };
      status = "succeeded";
      return { text: 'data: {"kind":"tool_result","data":{}}\n\ndata: {"kind":"status","data":{"status":"succeeded"}}\n\n' };
    },
    "GET /runs/r1": () => ({ json: { ...RUN, status, events: [] } }),
    "GET /runs/r1/artifacts": () => ({ json: { items: [] } }),
    ...extra,
  });
  return { calls, release: () => release() };
}

const OPEN = "Zmień proces rozmową: Architekt";

describe("Czat w edytorze procesu", () => {
  it("bez agenta, który potrafi wszystko, nie ma ośmiornicy", async () => {
    const { calls } = server({ "GET /processes/w1/assistant": () => ({ json: { agent: null, total: 0, busy: false } }) });
    renderApp(<App />, { route: "/processes/w1" });
    await screen.findByRole("button", { name: /^Zadanie · Analiza/ });
    await waitFor(() => expect(calls.some((c) => c.path === "/processes/w1/assistant")).toBe(true));
    expect(screen.queryByRole("button", { name: OPEN })).toBeNull();
  });

  it("agent zmienia szkic na schemacie, edycja czeka, a zmiany da się cofnąć", async () => {
    const user = userEvent.setup();
    const { calls, release } = server();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: OPEN }));
    const panel = await screen.findByRole("complementary", { name: "Asystent: Architekt" });
    await waitFor(() => expect(within(panel).getByRole("button", { name: "Wyślij" })).toBeEnabled());
    await user.type(within(panel).getByRole("textbox"), "Zmień nazwę{Enter}");

    // agent pracuje: paleta zostaje na miejscu (schemat nie skacze), ale jest zablokowana, i widać, kto pracuje
    await waitFor(() => expect(screen.getByRole("complementary", { name: "Rodzaje kroków" }).closest("[inert]")).not.toBeNull());
    expect(screen.getByText("Architekt pracuje…")).toBeInTheDocument();
    release();

    const step = await screen.findByRole("button", { name: /^Zadanie · Ocena ryzyka/ });
    expect(step.closest("[data-mark]")).toHaveAttribute("data-mark", "selected");
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(0);
    await waitFor(() => expect(screen.getByRole("complementary", { name: "Rodzaje kroków" }).closest("[inert]")).toBeNull());
    await waitFor(() => expect(screen.queryByText("Architekt pracuje…")).toBeNull());

    await user.click(await within(panel).findByRole("button", { name: "Cofnij zmiany" }));
    expect(await screen.findByRole("button", { name: /^Zadanie · Analiza/ })).toBeInTheDocument();
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual(SPEC));
    expect(within(panel).queryByRole("button", { name: "Cofnij zmiany" })).toBeNull();
  });

  it("„Nowa rozmowa” zakłada świeżą rozmowę, a agenta zmienia się w oknie", async () => {
    const user = userEvent.setup();
    const other = { agent_id: "a8", name: "Budowniczy", color: "blue" };
    const { calls } = server({
      "GET /processes/w1/assistant": () => ({ json: { agent: AGENT, total: 2, busy: false } }),
      "GET /processes/w1/assistant/agents": () => ({ json: { items: [AGENT, other], total: 2 } }),
      "POST /processes/w1/assistant": () => ({ json: { ...CONV, messages: [{ ...RUN, status: "succeeded", result_text: "Gotowe" }] } }),
    });
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: OPEN }));
    const opened = () => calls.filter((c) => c.method === "POST" && c.path === "/processes/w1/assistant").map((c) => c.body);
    await waitFor(() => expect(screen.getByRole("button", { name: "Nowa rozmowa" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Nowa rozmowa" }));
    await waitFor(() => expect(opened()).toEqual([{ agent_id: "a9", fresh: false }, { agent_id: "a9", fresh: true }]));

    await user.click(screen.getByRole("button", { name: "Wybierz agenta do pomocy" }));
    await user.click(await screen.findByRole("radio", { name: /Budowniczy/ }));
    expect(await screen.findByRole("complementary", { name: "Asystent: Budowniczy" })).toBeInTheDocument();
    await waitFor(() => expect(opened().at(-1)).toEqual({ agent_id: "a8", fresh: false }));
  });

  it("zmienione kroki: treść, nowe przejście i nowy krok, bez reszty", () => {
    const next: ProcessSpec = {
      ...SPEC,
      steps: [...SPEC.steps, { ...SPEC.steps[0]!, id: "s3" }],
      edges: [{ ...SPEC.edges[0]!, target: "s3" }, { ...SPEC.edges[0]!, id: "e2", source: "s3" }],
    };
    expect([...changedSteps(SPEC, next)].sort()).toEqual(["s1", "s3"]);
    expect(changedSteps(SPEC, SPEC).size).toBe(0);
  });
});
