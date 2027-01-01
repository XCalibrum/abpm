// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { newComponent } from "../pagesApi";

const style = { ...newComponent("style", []), id: "s" };
const kpi = { ...newComponent("kpi", []), id: "k", title: "Klienci", object_id: "o1" };

describe("Strony: styl graficzny", () => {
  it("systemowy w podglądzie, a po wyłączeniu własny tej strony", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: { id: "p1", name: "Raport", description: "", version: 1, can_edit: true, components: [kpi, style] } }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
      "POST /pages/style/preview": () => ({ json: { css: "", dropped: 0, system_look: "neon" } }),
    });
    renderApp(<App />, { route: "/config/pages/p1?element=s" });
    const preview = await screen.findByRole("group", { name: "Podgląd" });
    await waitFor(() => expect(preview.querySelector('[data-xlook="neon"]')).not.toBeNull());
    expect(screen.getByText("Styl z ustawień systemu: Neon (nocne centrum dowodzenia)")).toBeInTheDocument();

    await user.click(screen.getByRole("switch", { name: "Wyłącz styl systemowy" }));
    await waitFor(() => expect(preview.querySelector('[data-xlook="plain"]')).not.toBeNull());
    await user.click(screen.getByRole("button", { name: "Wybierz: Styl tej strony" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("radio", { name: "Szkic (ołówek na kartce z notesu)" }));
    await waitFor(() => expect(preview.querySelector('[data-xlook="sketch"]')).not.toBeNull());
  });
});
