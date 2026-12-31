// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";
import type { PackageSummary } from "../sharingApi";

const PKG: PackageSummary = {
  id: "p1",
  name: "Zestaw analityka",
  description: "Agent z wiedzą",
  items: [
    { kind: "knowledge", name: "Regulamin", dependency: true },
    { kind: "agent", name: "Analityk", dependency: false },
  ],
  owner_id: "u1",
  created_at: "2026-12-15T10:00:00Z",
};

describe("Współdzielenie", () => {
  it("pokazuje zapisane paczki z odnośnikiem do pobrania", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /transfer/packages": () => ({ json: { items: [PKG] } }) });
    renderApp(<App />, { route: "/config/sharing" });
    expect(await screen.findByText("Zestaw analityka")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pobierz: Zestaw analityka" })).toHaveAttribute("href", "/api/transfer/packages/p1/download");
  });

  it("buduje paczkę: wybór, zależności w podglądzie, zapis i przejście do paczki", async () => {
    const u = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /transfer/items?kind=object&q=&limit=25&offset=0": () => ({ json: { items: [], total: 0 } }),
      "GET /transfer/items?kind=agent&q=&limit=25&offset=0": () => ({ json: { items: [{ kind: "agent", id: "a1", name: "Analityk" }], total: 1 } }),
      "POST /transfer/resolve": () => ({
        json: { items: [{ kind: "knowledge", id: "k1", name: "Regulamin", dependency: true }, { kind: "agent", id: "a1", name: "Analityk", dependency: false }], external: [{ kind: "credential", name: "Klucz API" }] },
      }),
      "POST /transfer/packages": () => ({ status: 201, json: PKG }),
      "GET /transfer/packages/p1": () => ({ json: PKG }),
    });
    renderApp(<App />, { route: "/config/sharing/new" });
    await u.click(await screen.findByRole("tab", { name: /Agenci/ }));
    await u.click(await screen.findByRole("checkbox", { name: "Analityk" }));
    const contents = await screen.findByRole("region", { name: /Zawartość paczki \(2\)/ });
    expect(within(contents).getByText("Regulamin")).toBeInTheDocument();
    expect(within(contents).getByText("zależność")).toBeInTheDocument();
    expect(contents).toHaveTextContent("Klucz API");

    await u.type(screen.getByLabelText("Nazwa paczki"), "Zestaw analityka");
    await u.click(screen.getByRole("button", { name: "Utwórz paczkę" }));
    const created = calls.find((c) => c.method === "POST" && c.path === "/transfer/packages");
    expect(created?.body).toMatchObject({ name: "Zestaw analityka", with_dependencies: true, items: [{ kind: "agent", id: "a1" }] });
    expect(await screen.findByTestId("dive-stage")).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Pomiń animację" }));
    expect(await screen.findByRole("link", { name: "Pobierz" }, { timeout: 4000 })).toHaveAttribute("href", "/api/transfer/packages/p1/download");
  });

  it("nie tworzy paczki bez nazwy", async () => {
    const u = userEvent.setup();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /transfer/items?kind=object&q=&limit=25&offset=0": () => ({ json: { items: [{ kind: "object", id: "o1", name: "Klient" }], total: 1 } }), "POST /transfer/resolve": () => ({ json: { items: [{ kind: "object", id: "o1", name: "Klient", dependency: false }], external: [] } }) });
    renderApp(<App />, { route: "/config/sharing/new" });
    await u.click(await screen.findByRole("checkbox", { name: "Klient" }));
    await u.click(screen.getByRole("button", { name: "Utwórz paczkę" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Podaj nazwę paczki.");
  });

  it("importuje paczkę: podgląd, scena skoków i wynik dla każdego elementu", async () => {
    const u = userEvent.setup();
    const file = { format: "abpm.package/1", name: "Zestaw", items: [] };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /transfer/packages/inspect": () => ({
        json: { name: "Zestaw", description: "", items: [{ kind: "knowledge", name: "Regulamin", status: "new", allowed: true }, { kind: "agent", name: "Analityk", status: "exists", allowed: true }], missing: [{ kind: "credential", name: "Klucz API" }] },
      }),
      "POST /transfer/packages/import": () => ({
        status: 201,
        json: { results: [{ kind: "knowledge", name: "Regulamin", status: "created", message: "" }, { kind: "agent", name: "Analityk", status: "skipped", message: "Taki element już jest, zostaje bez zmian." }] },
      }),
    });
    renderApp(<App />, { route: "/config/sharing?tab=import" });
    await screen.findByText("Wybierz plik paczki");
    await u.upload(screen.getByTestId("import-file"), new File([JSON.stringify(file)], "paczka.json", { type: "application/json" }));
    expect(await screen.findByText("powstanie")).toBeInTheDocument();
    expect(screen.getByText("już jest, pominięty")).toBeInTheDocument();
    expect(screen.getByText(/Klucz API/)).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Importuj" }));
    await u.click(await screen.findByRole("button", { name: "Pomiń animację" }));
    expect(await screen.findByText("Utworzono: 1. Pominięto: 1. Nie udało się: 0.", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.getByText("Taki element już jest, zostaje bez zmian.")).toBeInTheDocument();
  });

  it("zły plik paczki kończy się komunikatem, a nie scenami", async () => {
    const u = userEvent.setup();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /transfer/packages/inspect": () => ({ status: 422, json: { error: { code: "validation_failed", message: "Popraw plik paczki.", issues: [{ code: "transfer.bad_format", message: "Oczekiwano formatu abpm.package/1.", path: "format" }] } } }),
    });
    renderApp(<App />, { route: "/config/sharing?tab=import" });
    await screen.findByText("Wybierz plik paczki");
    await u.upload(screen.getByTestId("import-file"), new File(["{\"format\":\"x\"}"], "zly.json", { type: "application/json" }));
    await waitFor(() => expect(screen.getAllByRole("alert").length).toBeGreaterThan(0));
    expect(screen.queryByTestId("dive-stage")).not.toBeInTheDocument();
  });
  it("sekcje zwijają się i rozwijają, a stan zostaje w ciasteczku po ponownym wejściu", async () => {
    document.cookie = "abpm_cards=; path=/; max-age=0";
    const u = userEvent.setup();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /transfer/packages/p1": () => ({ json: PKG }) });
    const first = renderApp(<App />, { route: "/config/sharing/p1" });
    const about = await screen.findByRole("region", { name: "Informacje" });
    expect(within(about).queryByText(/Elementów: 2/)).toBeVisible();
    await u.click(within(about).getByRole("button", { name: "Zwiń: Informacje" }));
    expect(within(about).getByRole("button", { name: "Rozwiń: Informacje" })).toHaveAttribute("aria-expanded", "false");
    expect(within(about).queryByText(/Elementów: 2/)).not.toBeVisible();
    expect(decodeURIComponent(document.cookie)).toContain('"sharing.about":true');
    first.unmount();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /transfer/packages/p1": () => ({ json: PKG }) });
    renderApp(<App />, { route: "/config/sharing/p1" });
    const again = await screen.findByRole("region", { name: "Informacje" });
    expect(within(again).getByRole("button", { name: "Rozwiń: Informacje" })).toBeInTheDocument(); // pamięta stan
    await u.click(within(again).getByRole("button", { name: "Rozwiń: Informacje" }));
    expect(decodeURIComponent(document.cookie)).not.toContain("sharing.about");
    document.cookie = "abpm_cards=; path=/; max-age=0";
  });
});

describe("Edycja paczki", () => {
  it("nazwa zapisuje się sama, usunięcie po potwierdzeniu idzie od razu", async () => {
    let current: PackageSummary = PKG;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /transfer/packages/p1": () => ({ json: current }),
      "PUT /transfer/packages/p1": (body) => {
        const { name, remove } = body as { name: string; remove: number[] };
        current = { ...current, name, items: current.items.filter((_, n) => !remove.includes(n)) };
        return { json: current };
      },
    });
    const bodies = () => calls.filter((c) => c.method === "PUT").map((c) => c.body);
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/sharing/p1/edit" });
    const name = await screen.findByDisplayValue("Zestaw analityka");
    expect(screen.queryByRole("button", { name: "Zapisz" })).toBeNull();
    await user.clear(name);
    await user.type(name, "Zestaw");
    await saveForm(user);
    await waitFor(() => expect(bodies()).toEqual([expect.objectContaining({ name: "Zestaw", remove: [], items: [] })]));
    await user.click(screen.getByRole("button", { name: "Usuń z paczki: Regulamin" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(bodies()[1]).toMatchObject({ remove: [0] }));
    await waitFor(() => expect(screen.queryByText("Regulamin")).toBeNull());
    // ostatniego elementu nie da się usunąć
    expect(screen.getByRole("button", { name: "Usuń z paczki: Analityk" })).toBeDisabled();
  });
});
