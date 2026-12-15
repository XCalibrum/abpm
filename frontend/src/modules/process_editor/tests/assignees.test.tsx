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
  name: "Zgłoszenia",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [{ id: "s1", pool: "p1", kind: "task", title: "Analiza", instructions: "", max_rounds: 3 }],
  edges: [],
  start: "s1",
};
const detail = (spec: ProcessSpec): ProcessDetail => ({ id: "w1", name: spec.name, description: "", pools: [{ id: "p1", name: "Analityk", agent_id: "a1", agent_name: "Analityk", avatar: { color: "teal" as const, variant: 0 }, missing: false }], step_count: spec.steps.length, ready: false, issue_count: 0, version: 1, published_version: 1, has_unpublished_changes: false, updated_at: "", spec, issues: [] });

describe("Przydział zadania manualnego", () => {
  it("wskazana grupa i osoby trafiają do kroku, a „Tylko wskazani” pojawia się po pierwszym wyborze", async () => {
    const user = userEvent.setup();
    const manual = insertStep(SPEC, { after: "s1", pool: "p1" }, "manual", "Dane klienta")?.spec as ProcessSpec;
    const id = manual.steps.find((s) => s.kind === "manual")?.id as string;
    let saved: ProcessSpec | undefined;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [] } }),
      "GET /processes/w1": () => ({ json: detail(manual) }),
      "PUT /processes/w1": (body) => ((saved = body as ProcessSpec), { json: detail(saved) }),
      "GET /sharing/groups": () => ({ json: { items: [{ id: "g1", name: "Księgowość", description: "", member_count: 2 }], total: 1 } }),
      "GET /sharing/people": () => ({ json: { items: [{ id: "u2", username: "anna", display_name: "Anna Nowak" }], total: 1 } }),
    });
    renderApp(<App />, { route: `/processes/w1/steps/${id}/form` });
    const section = await screen.findByRole("region", { name: "Kto widzi zadanie" });
    expect(within(section).queryByRole("switch", { name: "Tylko wskazani" })).toBeNull();
    await user.click(await within(section).findByRole("button", { name: "Wybierz osoby i grupy" }));
    await user.click(await screen.findByRole("radio", { name: "Grupy" }));
    await user.click(await screen.findByRole("switch", { name: /Księgowość/ }));
    await user.keyboard("{Escape}");
    await user.click(await within(section).findByRole("switch", { name: "Tylko wskazani" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toBeDefined());
    expect(saved?.steps.find((s) => s.id === id)?.assignees).toEqual({ user_ids: [], group_ids: ["g1"], only: true });
  });
});
