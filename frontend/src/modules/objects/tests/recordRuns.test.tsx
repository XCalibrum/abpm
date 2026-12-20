// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const PARENT = { id: "o1", key: "klient", name: "Klient", fields: [{ key: "nazwa", label: "Nazwa", type: "text", required: false, unique: false, filterable: false, options: [] }] };
const GROUP = { process_id: "p1", process: "Analiza klienta", total: 12, statuses: { succeeded: 11, failed: 1 }, last_at: "2026-12-01T10:00:00+00:00", last_status: "succeeded" };
const RUN = { id: "l1", run_id: "run1", process_id: "p1", process: "Analiza klienta", status: "succeeded", current_step: null, summary: "", error: null, role: "attached", linked_at: "2026-12-01T10:00:00+00:00", finished_at: null };

const api = () =>
  mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /objects/o1": () => ({ json: PARENT }),
    "GET /objects/o1/records/r1": () => ({ json: { data: { nazwa: "Acme" } } }),
    "GET /objects/o1/related-lists": () => ({ json: { items: [] } }),
    "GET /process-runs/by-record/summary": () => ({ json: { items: [GROUP] } }),
    "GET /process-runs/by-record": () => ({ json: { items: [RUN], total: 12 } }),
    "GET /process-runs/by-record/l1/snapshot": () => ({ json: { snapshot: { Nazwa: "Acme" } } }),
  });

describe("Procesy z tym rekordem", () => {
  afterEach(() => localStorage.removeItem("abpm.advanced"));

  it("poza widokiem zaawansowanym nie ma sekcji ani listy powiązanej do dodania", async () => {
    const calls = api();
    renderApp(<App />, { route: "/config/objects/o1/data/r1" });
    await screen.findByDisplayValue("Acme");
    expect(screen.queryByText("Procesy z tym rekordem")).not.toBeInTheDocument();
    expect(screen.queryByText("Dodaj listę powiązaną")).not.toBeInTheDocument();
    expect(calls.some((c) => c.path.startsWith("/process-runs/by-record"))).toBe(false);
  });

  it("w widoku zaawansowanym nic nie ładuje się do rozwinięcia, potem zbiorczo per proces, stronami i z migawką na żądanie", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/data/r1" });
    await user.click(await screen.findByRole("button", { name: /Procesy z tym rekordem/ }));
    await user.click(await screen.findByRole("button", { name: /Analiza klienta/ }));
    await screen.findByRole("link", { name: "Analiza klienta" });
    const list = calls.find((c) => c.path.startsWith("/process-runs/by-record?"))!;
    expect(list.path).toContain("process_id=p1");
    expect(list.path).toContain("limit=10");
    expect(calls.some((c) => c.path.includes("/snapshot"))).toBe(false);
    await user.click(screen.getByRole("button", { name: "Stan rekordu przy starcie" }));
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/process-runs/by-record/l1/snapshot"))).toBe(true));
    expect(await screen.findByText("Nazwa", { selector: "dt" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Następna strona" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("offset=10"))).toBe(true));
  });
});
