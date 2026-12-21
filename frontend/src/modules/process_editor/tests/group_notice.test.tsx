// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { insertStep, type ProcessDetail, type ProcessSpec } from "../processApi";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(() => installFlowPolyfills());

const SPEC: ProcessSpec = {
  name: "Powiadomienie dla grupy",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [{ id: "s1", pool: "p1", kind: "task", title: "Analiza", instructions: "", max_rounds: 3 }],
  edges: [],
  start: "s1",
  inputs: { sections: [{ title: "", columns: 1, fields: [{ key: "odbiorcy", label: "Odbiorcy", type: "group", required: true, help: "", options: [] }] }] },
};
const detail = (spec: ProcessSpec): ProcessDetail => ({ id: "w1", name: spec.name, description: "", pools: [{ id: "p1", name: "Analityk", agent_id: "a1", agent_name: "Analityk", avatar: { color: "teal" as const, variant: 0 }, missing: false }], step_count: spec.steps.length, ready: false, issue_count: 0, version: 1, published_version: 1, has_unpublished_changes: false, updated_at: "", spec, issues: [] });

describe("Zadanie do odhaczenia dla grupy z parametru", () => {
  it("krok bez formularza, odbiorcy z parametru, osobne zadania i powiadomienie trafiają do definicji", async () => {
    const user = userEvent.setup();
    const manual = insertStep(SPEC, { after: "s1", pool: "p1" }, "manual", "Informacja")?.spec as ProcessSpec;
    const id = manual.steps.find((s) => s.kind === "manual")?.id as string;
    let saved: ProcessSpec | undefined;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [] } }),
      "GET /processes/w1": () => ({ json: detail(manual) }),
      "PUT /processes/w1": (body) => ((saved = body as ProcessSpec), { json: detail(saved) }),
    });
    renderApp(<App />, { route: `/processes/w1/steps/${id}/form` });
    await user.click(await screen.findByRole("switch", { name: "Do odhaczenia" }));
    expect(screen.getByLabelText("Treść")).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: "Powiadomienie na pulpicie" }));
    const section = screen.getByRole("region", { name: "Kto widzi zadanie" });
    await user.click(within(section).getByRole("switch", { name: "Odbiorcy" }));
    await user.click(within(section).getByRole("switch", { name: "Osobne zadanie dla każdej osoby" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toBeDefined());
    const step = saved?.steps.find((s) => s.id === id);
    expect(step?.ack).toBe(true);
    expect(step?.notify).toBe(true);
    expect(step?.form?.sections).toEqual([]);
    expect(step?.assignees).toMatchObject({ sources: ["input:odbiorcy"], split: true });
  });
});
