// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const setting = (key: string, value: unknown) => ({ key, kind: typeof value === "boolean" ? "bool" : "int", value, default: value, advanced: false });

describe("Ustawienia: Optymalizacja", () => {
  it("włącza kompilator i pokazuje próg śladów", async () => {
    const saved: unknown[] = [];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /settings": () => ({ json: { items: [setting("compiler.enabled", false), setting("compiler.min_traces", 20)] } }),
      "PUT /settings/compiler.enabled": (body) => (saved.push(body), { json: setting("compiler.enabled", true) }),
    });
    renderApp(<App />, { route: "/settings?tab=optimization" });
    const card = await screen.findByRole("region", { name: "Kompilator" });
    await userEvent.click(within(card).getByRole("switch", { name: "Buduj programy z powtarzalnych kroków" }));
    await waitFor(() => expect(saved).toEqual([{ value: true }]));
    expect(await within(card).findByLabelText("Po ilu podobnych przebiegach powstaje program")).toHaveValue(20);
    expect(screen.getByRole("region", { name: "Doktor procesów" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Asystent napraw" })).toBeInTheDocument();
  });
});
