// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

describe("filtry listy procesów", () => {
  it("element startowy, zadania dla ludzi i agent z okna wyboru", async () => {
    const u = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes": () => ({ json: { items: [], total: 0, letters: [], folder_counts: {}, all_total: 4 } }),
      "GET /folders": () => ({ json: { items: [] } }),
      "GET /agents": () => ({ json: { items: [{ id: "a1", name: "Analityk" }], total: 1 } }),
    });
    renderApp(<App />, { route: "/processes" });
    const queries = () => calls.filter((c) => c.path.startsWith("/processes?")).map((c) => new URL(c.path, "http://x").searchParams);
    await u.click(await screen.findByRole("button", { name: "Filtry" }));
    await u.click(screen.getByRole("button", { name: "Wybierz: Element startowy" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("switch", { name: "Zdarzenie" }));
    await u.keyboard("{Escape}");
    await u.click(within(screen.getByRole("radiogroup", { name: "Zadania dla ludzi" })).getByRole("radio", { name: "Tak" }));
    await u.click(screen.getByRole("button", { name: "Wybierz: Agent" }));
    await u.click(await within(await screen.findByRole("dialog")).findByRole("switch", { name: /Analityk/ }));
    await u.keyboard("{Escape}");
    await waitFor(() => {
      const q = queries().at(-1)!;
      expect([q.get("trigger"), q.get("human_tasks"), q.get("agent")]).toEqual(["event", "true", "a1"]);
    });
    await u.click(screen.getByRole("button", { name: "Usuń filtr: Agent" }));
    await waitFor(() => expect(queries().at(-1)!.get("agent")).toBeNull());
  });
});
