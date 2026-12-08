// SPDX-License-Identifier: LicenseRef-ABPM
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { HistoryCard } from "../HistoryCard";

const run = (id: string, prompt: string, status = "succeeded") => ({ id, status, prompt, result_text: `Wynik ${id}`, error: null, model: "sonnet", cost_usd: null, num_turns: null, duration_ms: null, created_at: "2026-11-23T10:00:00Z" });

describe("Historia pracy agenta", () => {
  it("pokazuje uruchomienia stronami (kursor), filtr statusu trafia do zapytania", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /runs?agent_id=a1&limit=20": () => ({ json: { items: [run("r1", "Pierwsze zadanie")], next_cursor: "K1" } }),
      "GET /runs?agent_id=a1&limit=20&cursor=K1": () => ({ json: { items: [run("r2", "Drugie zadanie")], next_cursor: null } }),
      "GET /runs?agent_id=a1&limit=20&status=failed": () => ({ json: { items: [], next_cursor: null } }),
    });
    renderApp(<HistoryCard agentId="a1" />);
    expect(await screen.findByText("Pierwsze zadanie")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Załaduj więcej" }));
    expect(await screen.findByText("Drugie zadanie")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Załaduj więcej" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Nieudane" }));
    expect(await screen.findByText("Agent jeszcze nic nie robił.")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/runs?agent_id=a1&limit=20&status=failed")).toBe(true);
  });

  it("czas, koszt i model tylko w widoku zaawansowanym; brak pomiaru jako „—”", async () => {
    localStorage.setItem("abpm.advanced", "1");
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /runs?agent_id=a1&limit=20": () => ({ json: { items: [run("r1", "Zadanie")], next_cursor: null } }) });
    renderApp(<HistoryCard agentId="a1" />);
    expect(await screen.findByText(/Czas: — · tury: — · koszt: — · model: sonnet/)).toBeInTheDocument();
    localStorage.removeItem("abpm.advanced");
  });

  it("usuwa wybrany wpis historii, trwającego nie da się usunąć", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /runs?agent_id=a1&limit=20": () => ({ json: { items: [run("r1", "Pierwsze zadanie"), run("r2", "Drugie zadanie"), run("r3", "Trwa", "running")], next_cursor: null } }),
      "DELETE /runs/r1": () => ({ status: 204 }),
    });
    renderApp(<HistoryCard agentId="a1" />);
    await user.click(await screen.findByText("Pierwsze zadanie"));
    expect(screen.getAllByRole("button", { name: "Usuń wpis" })).toHaveLength(2);
    await user.click(screen.getAllByRole("button", { name: "Usuń wpis" })[0]!);
    expect(screen.queryByText("Pierwsze zadanie")).not.toBeInTheDocument();
    expect(screen.getByText("Drugie zadanie")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "DELETE" && c.path === "/runs/r1")).toBe(true);
  });
});
