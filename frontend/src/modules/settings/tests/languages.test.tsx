// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { applyTranslations } from "@/shared/i18n";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const BASE = [
  { code: "pl", name: "Polski", builtin: true, slot: 1 },
  { code: "en", name: "English", builtin: true, slot: 2 },
];
const WITH_IT = { languages: [...BASE, { code: "it", name: "Italiano", builtin: false, slot: null }], overrides: { it: { "common.save": "Salva" } } };

function routes(snapshot: object, extra: Record<string, () => object> = {}) {
  return {
    "GET /me": () => ({ json: ADMIN }),
    "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
    "GET /settings": () => ({ json: { items: [] } }),
    "GET /translations": () => ({ json: snapshot }),
    ...extra,
  };
}

describe("Zakładka Języki w ustawieniach", () => {
  // migawkę języków aplikacja pobiera raz na wczytanie strony, w testach podajemy ją wprost
  afterEach(() => applyTranslations({ languages: BASE, overrides: {} }));

  it("zmiana tekstu zapisuje nadpisanie dla wybranego języka", async () => {
    const user = userEvent.setup();
    const mock = mockApi(routes({ languages: BASE, overrides: {} }, { "PUT /translations/pl/common.cancel": () => ({ status: 204, json: null }) }));
    renderApp(<App />, { route: "/settings?tab=languages" });
    const card = await screen.findByRole("region", { name: "Teksty aplikacji" });
    await user.type(within(card).getByLabelText("Szukaj tekstu"), "common.cancel{Enter}");
    // etykieta to tekst w języku wzorcowym (dla polskiego: angielski), nad nią miejsce w aplikacji, bez klucza
    const field = await within(card).findByLabelText("Cancel");
    expect(within(card).getByRole("heading", { name: "Wspólne elementy (menu, listy, okna)" })).toBeInTheDocument();
    expect(within(card).queryByText("common.cancel")).not.toBeInTheDocument();
    await user.clear(field);
    await user.type(field, "Odpuść");
    await user.tab();
    const put = mock.find((c) => c.method === "PUT" && c.path === "/translations/pl/common.cancel");
    expect(put?.body).toEqual({ value: "Odpuść" });
  });

  it("trzeci język: etykieta po polsku, pole z wartością włoską", async () => {
    const user = userEvent.setup();
    const mock = mockApi(routes(WITH_IT, { "PUT /translations/it/common.cancel": () => ({ status: 204, json: null }) }));
    applyTranslations(WITH_IT);
    renderApp(<App />, { route: "/settings?tab=languages&texts=it" });
    const card = await screen.findByRole("region", { name: "Teksty aplikacji" });
    // nowy język zaczyna od tekstów bez tłumaczenia
    expect(within(card).getByRole("radio", { name: "Bez tłumaczenia" })).toBeChecked();
    await user.click(within(card).getByRole("radio", { name: "Wszystkie" }));
    await user.type(within(card).getByLabelText("Szukaj tekstu"), "common.save{Enter}");
    expect(await within(card).findByLabelText("Zapisz")).toHaveValue("Salva");
    await user.clear(within(card).getByLabelText("Szukaj tekstu"));
    await user.type(within(card).getByLabelText("Szukaj tekstu"), "common.cancel{Enter}");
    const field = await within(card).findByLabelText("Anuluj");
    await user.type(field, "Annulla");
    await user.tab();
    expect(mock.find((c) => c.method === "PUT" && c.path === "/translations/it/common.cancel")?.body).toEqual({ value: "Annulla" });
  });

  it("miejsce w aplikacji zawęża teksty do jednej grupy", async () => {
    const user = userEvent.setup();
    mockApi(routes({ languages: BASE, overrides: {} }));
    renderApp(<App />, { route: "/settings?tab=languages" });
    const card = await screen.findByRole("region", { name: "Teksty aplikacji" });
    await user.click(within(card).getByRole("button", { name: "Wybierz: Miejsce w aplikacji" }));
    await user.click(await screen.findByRole("radio", { name: "Ustawienia" }));
    expect(await within(card).findByRole("heading", { name: "Ustawienia" })).toBeInTheDocument();
    expect(within(card).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Ustawienia"]);
  });

  it("dodanie języka z listy popularnych w podwidoku", async () => {
    const user = userEvent.setup();
    const mock = mockApi(routes({ languages: BASE, overrides: {} }, { "POST /translations/languages": () => ({ status: 201, json: {} }) }));
    renderApp(<App />, { route: "/settings?tab=languages" });
    await user.click(await screen.findByRole("button", { name: "Dodaj język" }));
    await user.type(await screen.findByLabelText("Szukaj języka"), "wło");
    expect(screen.queryByRole("button", { name: /Deutsch/ })).not.toBeInTheDocument();
    await user.clear(screen.getByLabelText("Szukaj języka"));
    await user.type(screen.getByLabelText("Szukaj języka"), "ital");
    await user.click(screen.getByRole("button", { name: /Italiano/ }));
    expect(screen.getByLabelText("Kod języka (np. de, pt-BR)")).toHaveValue("it");
    await user.click(screen.getByRole("button", { name: "Dodaj" }));
    await waitFor(() => expect(mock.find((c) => c.method === "POST" && c.path === "/translations/languages")?.body).toEqual({ code: "it", name: "Italiano" }));
  });

  it("usunięcie dodanego języka po potwierdzeniu, polskiego i angielskiego nie da się usunąć", async () => {
    const user = userEvent.setup();
    const mock = mockApi(routes(WITH_IT, { "DELETE /translations/languages/it": () => ({ status: 204, json: null }) }));
    applyTranslations(WITH_IT);
    renderApp(<App />, { route: "/settings?tab=languages" });
    await screen.findByRole("button", { name: "Usuń język Italiano" });
    expect(screen.queryByRole("button", { name: "Usuń język Polski" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Usuń język English" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Usuń język Italiano" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(mock.find((c) => c.method === "DELETE" && c.path === "/translations/languages/it")).toBeTruthy());
  });
});
