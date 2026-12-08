// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { MemoryCard, type MemoryItem } from "../MemoryCard";

const ITEM: MemoryItem = { id: "m1", run_id: "r1", kind: "run", title: "Sprawdź fakturę", text: "Zadanie: Sprawdź fakturę\n\nWynik: **OK**", created_at: "2026-11-23T10:00:00Z" };

describe("Pamięć agenta", () => {
  it("pokazuje wpisy po zadaniach, pozwala dodać notatkę i usunąć wpis", async () => {
    const user = userEvent.setup();
    let items = [ITEM];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents/a1/memory?limit=20": () => ({ json: { items, total: items.length, next_cursor: null } }),
      "POST /agents/a1/memory": (b) => ((items = [{ ...ITEM, id: "m2", kind: "note", title: "Zawsze pytaj o NIP", text: (b as { text: string }).text }, ...items]), { status: 201, json: items[0] }),
      "DELETE /agents/a1/memory/m1": () => ((items = items.filter((i) => i.id !== "m1")), { status: 204 }),
    });
    renderApp(<MemoryCard agentId="a1" remembers />);
    expect(await screen.findByText("Sprawdź fakturę")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dodaj notatkę" }));
    await user.type(screen.getByLabelText("Notatka dla agenta"), "Zawsze pytaj o NIP");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(await screen.findAllByText("Zawsze pytaj o NIP")).not.toHaveLength(0);
    await user.click(screen.getByText("Sprawdź fakturę"));
    await user.click(within(screen.getByText("Sprawdź fakturę").closest("li") as HTMLElement).getByRole("button", { name: "Usuń wpis" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/agents/a1/memory/m1")).toBe(true));
    await waitFor(() => expect(screen.queryByText("Sprawdź fakturę")).not.toBeInTheDocument());
  });

  it("zapominalski agent: informacja, że nie zapisuje pamięci; pusta lista", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /agents/a1/memory?limit=20": () => ({ json: { items: [], total: 0, next_cursor: null } }) });
    renderApp(<MemoryCard agentId="a1" remembers={false} />);
    expect(await screen.findByText(/zapominalski/)).toBeInTheDocument();
    expect(screen.getByText(/Pamięć jest pusta/)).toBeInTheDocument();
  });
});
