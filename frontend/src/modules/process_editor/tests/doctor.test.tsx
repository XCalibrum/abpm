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

  it("pokazuje wynik próby na historii z różnicami", async () => {
    const check = { status: "done", total: 2, same: 1, cases: [{ title: "Krok A", same: false, note: "brak kursu", was: "4,30", now: "BRAK DANYCH" }] };
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        const body = view("awaiting");
        const found = url.endsWith("/verify") ? { ...body, case: { ...body.case, proposal: { ...proposal, check } } } : body;
        return Promise.resolve(new Response(JSON.stringify(found), { status: 200, headers: { "content-type": "application/json" } }));
      }),
    );
    render(
      <MemoryRouter initialEntries={["/processes/p1/doctor"]}>
        <Routes>
          <Route path="processes/:processId/doctor" element={<DoctorPage />} />
        </Routes>
      </MemoryRouter>,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Sprawdź na historii" }));
    expect(await screen.findByText("Zgodne z historią: 1 z 2")).toBeInTheDocument();
    expect(screen.getByText("brak kursu")).toBeInTheDocument();
    expect(calls.some((c) => c.startsWith("POST") && c.endsWith("/repair/doctor/p1/verify"))).toBe(true);
  });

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
