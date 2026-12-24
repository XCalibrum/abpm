// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DoctorPage } from "../DoctorPage";

const proposal = { ai: true, verdict: "improve", summary: "Można krócej.", findings: [], changes: [{ title: "Krok A", before: "stare", after: "nowe polecenie" }] };
const view = (status: string) => ({ process_name: "Kursy", runs: 12, threshold: 10, case: { id: "c1", status, proposal, resolution: {} } });

describe("Doktor procesów", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("pokazuje diagnozę i stosuje ją do szkicu", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        const body = JSON.stringify(view(url.endsWith("/apply") ? "resolved" : "awaiting"));
        return Promise.resolve(new Response(body, { status: 200, headers: { "content-type": "application/json" } }));
      }),
    );
    render(
      <MemoryRouter initialEntries={["/processes/p1/doctor"]}>
        <Routes>
          <Route path="processes/:processId/doctor" element={<DoctorPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("nowe polecenie")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Zastosuj do szkicu" }));
    expect(await screen.findByText(/Diagnoza zastosowana w szkicu/)).toBeInTheDocument();
    expect(calls.some((c) => c.startsWith("POST") && c.endsWith("/repair/doctor/p1/apply"))).toBe(true);
  });
});
