// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import type { RunDetail } from "../runsApi";

const BASE = { process_id: "w1", process_version: 1, current_step: "s1", current_title: "Rozdziel", input: "", summary: "", error: null, wake_at: null, created_at: "2026-12-01T10:00:00", finished_at: null };
const step = (step_id: string, title: string, kind: "fork" | "task") => ({ id: step_id, step_id, title, kind, status: "failed" as const, output: "", note: "", agent_run_id: null, agent: null, artifacts: [], started_at: "2026-12-01T10:00:00", finished_at: null });
const RUN: RunDetail = {
  ...BASE,
  id: "r1",
  name: "Zamówienie",
  status: "failed",
  error: "Gałąź nie doszła.",
  steps: [step("s0", "Przyjęcie", "task"), step("s1", "Rozdziel", "fork")],
  tasks: [],
  result: "",
  handled_error: null,
  rolled_back: 2,
  branches: [{ ...BASE, id: "b1", name: "Zamówienie", status: "paused", parent_run_id: "r1", branch_name: "Magazyn", fork_step: "s1", fork_title: "Rozdziel", current_title: "Pakowanie" }],
};

describe("przebieg z gałęziami", () => {
  it("pokazuje gałęzie, cofnięte zapisy i wznawia od wybranego kroku z punktem zatrzymania", async () => {
    const sent: unknown[] = [];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /process-runs/r1": () => ({ json: RUN }),
      "GET /process-runs/r1/timeline": () => ({ json: { run_id: "r1", status: "failed", started_at: "", finished_at: null, spec: { name: "Z", description: "", pools: [], start: "s0", edges: [], steps: [{ id: "s0", title: "Przyjęcie", kind: "task" }, { id: "s2", title: "Wysyłka", kind: "task" }] }, events: [] } }),
      "POST /process-runs/r1/resume": (body) => {
        sent.push(body);
        return { json: RUN };
      },
    });
    renderApp(<App />, { route: "/runs/r1" });
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: /Magazyn.*Pakowanie/ })).toHaveAttribute("href", "/runs/b1");
    expect(screen.getByText("Cofnięto zapisy rekordów: 2.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Wznów od kroku" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(within(dialog).getByRole("radiogroup", { name: "Od którego kroku" })).getByRole("radio", { name: "Rozdziel" }));
    await user.click(await within(dialog).findByRole("radio", { name: "Wysyłka" }));
    await user.click(within(dialog).getByRole("button", { name: "Wznów" }));
    expect(sent).toEqual([{ from_step: "s1", stop_at: "s2" }]);
  });

  it("z punktu zatrzymania idzie dalej", async () => {
    const sent: string[] = [];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /process-runs/r1": () => ({ json: { ...RUN, status: "paused", error: null, rolled_back: 0 } }),
      "POST /process-runs/r1/continue": () => {
        sent.push("continue");
        return { json: RUN };
      },
    });
    renderApp(<App />, { route: "/runs/r1" });
    await userEvent.setup().click(await screen.findByRole("button", { name: "Idź dalej" }));
    expect(sent).toEqual(["continue"]);
  });
});
