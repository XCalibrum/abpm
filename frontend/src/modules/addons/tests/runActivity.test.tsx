// SPDX-License-Identifier: LicenseRef-ABPM
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import { loadAddon, setAddonImporter } from "../sdk";

describe("panel przebiegu dla dodatków", () => {
  it("SDK daje panel tylko do odczytu z krokami przebiegu", async () => {
    setAddonImporter(async () => ({}));
    await loadAddon("/x.js");
    const sdk = (window as unknown as { XBPM: { panels: { RunActivity: React.ComponentType<{ runId: string }> } } }).XBPM;
    const step = { id: "s1", step_id: "a", title: "Włącz światło", kind: "service_call", status: "done", output: "gotowe", note: "", agent_run_id: null, agent: null, artifacts: [], started_at: "", finished_at: null };
    const calls = mockApi({
      "GET /process-runs/r1": () => ({ json: { id: "r1", name: "Wieczór", status: "succeeded", steps: [step], error: null } }),
    });
    const { RunActivity } = sdk.panels;
    renderApp(<RunActivity runId="r1" />);
    expect(await screen.findByText("Włącz światło")).toBeInTheDocument();
    expect(screen.getByText("Wieczór")).toBeInTheDocument();
    expect(screen.getByText("gotowe")).toBeInTheDocument();
    expect(calls.every((c) => c.method === "GET")).toBe(true);
  });
});
