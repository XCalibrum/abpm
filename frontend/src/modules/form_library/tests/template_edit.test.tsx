// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";

const TEMPLATE = {
  id: "t1",
  name: "Zamówienie",
  description: "",
  visibility: "private",
  folder_id: null,
  can_edit: true,
  revision: "r1",
  form: { sections: [{ title: "", columns: 1, fields: [{ key: "klient", label: "Klient", type: "text", required: false, help: "", options: [] }] }] },
  values: {},
};

describe("edycja szablonu formularza", () => {
  it("dostęp dla osób i grup otwiera się z sekcji „Podstawowe informacje”", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /form-templates/t1": () => ({ json: TEMPLATE }),
      "GET /sharing/form_template/t1": () => ({ json: { name: "Zamówienie", visibility: "private", users: [], groups: [], dependencies: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/forms/t1" });
    const basics = await screen.findByRole("region", { name: "Podstawowe informacje" });
    await user.click(within(basics).getByRole("button", { name: "Dostęp dla osób i grup" }));
    expect(await screen.findByRole("button", { name: /Dodaj osobę/ })).toBeInTheDocument();
  });

  it("samo otwarcie niczego nie wysyła, a zmiana nazwy zapisuje się sama", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /form-templates/t1": () => ({ json: TEMPLATE }),
      "PUT /form-templates/t1?base=r1": (body) => ({ json: { ...TEMPLATE, ...(body as object), revision: "r2" } }),
    });
    const puts = () => calls.filter((c) => c.method === "PUT");
    const user = userEvent.setup();
    renderApp(<App />, { route: "/forms/t1" });
    const name = await screen.findByDisplayValue("Zamówienie");
    expect(screen.queryByRole("button", { name: "Zapisz" })).toBeNull();
    await user.click(screen.getByRole("tab", { name: "Układ pól" }));
    expect(screen.queryByRole("radio", { name: "Podgląd" })).toBeNull();
    await saveForm(user);
    expect(puts()).toEqual([]);
    await user.clear(name);
    await user.type(name, "Oferta");
    await saveForm(user);
    await waitFor(() => expect(puts().map((c) => c.body)).toEqual([expect.objectContaining({ name: "Oferta" })]));
  });
});
