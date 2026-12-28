// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const GROUP = {
  version: 2, step_id: "licz", title: "Licz", shape: "ab12", traces: 25, tokens_avg: 900, match: 4, mismatch: 1, guard: 0, error: 0,
  program: { id: "p1", state: "broken", script: "def main(data): ...", reason: "podwojone", active: false, used: 0 },
};

describe("Kompilator procesu", () => {
  it("włącza sprawdzony program zamiast agenta", async () => {
    const sent: unknown[] = [];
    const group = { ...GROUP, match: 6, mismatch: 0, program: { ...GROUP.program, state: "shadow", reason: "" } };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /compiler/processes/x": () => ({ json: { process_name: "Podwajanie", enabled: true, needed: 20, matches_needed: 5, groups: [group] } }),
      "PUT /compiler/programs/p1": (body) => (sent.push(body), { status: 204 }),
    });
    renderApp(<App />, { route: "/processes/x/compiler" });
    await userEvent.click(await screen.findByRole("switch", { name: "Licz programem zamiast agenta" }));
    await waitFor(() => expect(sent).toEqual([{ active: true }]));
  });

  it("pokazuje stan programu i pozwala go usunąć", async () => {
    let removed = false;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /compiler/processes/x": () => ({ json: { process_name: "Podwajanie", enabled: true, needed: 20, matches_needed: 5, groups: [removed ? { ...GROUP, program: null } : GROUP] } }),
      "DELETE /compiler/programs/p1": () => ((removed = true), { status: 204 }),
    });
    renderApp(<App />, { route: "/processes/x/compiler" });
    expect(await screen.findByText("Program wyłączony po rozjeździe")).toBeInTheDocument();
    expect(screen.getByText("Zgodne: 4, rozjazdy: 1, poza zakresem: 0, błędy: 0")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Usuń program: Licz" }));
    await waitFor(() => expect(screen.getByText("Zbieranie śladów: 25 z 20")).toBeInTheDocument());
  });
});
