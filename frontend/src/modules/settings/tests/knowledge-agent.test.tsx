// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const setting = (key: string, value: unknown) => ({ key: `relations.${key}`, kind: typeof value === "boolean" ? "bool" : "int", value, default: value, advanced: false });

describe("Ustawienia: agent powiązań wiedzy", () => {
  it("włącza agenta, pokazuje limity i historię bez treści", async () => {
    const saved: unknown[] = [];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /settings": () => ({ json: { items: [setting("agent_enabled", false), setting("agent_runtime", ""), setting("agent_per_round", 5), setting("agent_daily_limit", 50)] } }),
      "PUT /settings/relations.agent_enabled": (body) => (saved.push(body), { json: setting("agent_enabled", true) }),
      "GET /knowledge-agent/jobs": () => ({
        json: { total: 1, items: [{ id: "j1", unit_kind: "process", run_id: "p1", owner: "jan", status: "succeeded", added: 2, error: null, updated_at: "2026-01-02T10:00:00+00:00" }] },
      }),
    });
    renderApp(<App />, { route: "/settings?tab=processes" });
    const card = await screen.findByRole("region", { name: "Agent powiązań wiedzy" });
    expect(await within(card).findByRole("link", { name: "Przebieg procesu" })).toHaveAttribute("href", "/runs/p1");
    expect(within(card).getByText("Dopisane: 2")).toBeInTheDocument();
    expect(within(card).queryByLabelText("Ile zapytań do AI na dobę")).not.toBeInTheDocument();
    await userEvent.click(within(card).getByRole("switch", { name: "Dopisuj powiązania w tle" }));
    await waitFor(() => expect(saved).toEqual([{ value: true }]));
    expect(await within(card).findByLabelText("Ile zapytań do AI na dobę")).toHaveValue(50);
    expect(within(card).getByLabelText("Ile prac na jedno przejście")).toHaveValue(5);
  });
});
