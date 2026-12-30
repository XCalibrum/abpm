// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

function api() {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
    "GET /settings": () => ({ json: { items: [] } }),
    "GET /agents": () => ({ json: { items: [] } }),
    "GET /processes": () => ({ json: { items: [] } }),
    "GET /settings/claude-cli": () => ({ json: { installed: true, ready: true, version: "2.1.330", problem: null } }),
  });
}

describe("AppShell", () => {
  it("pokazuje logo i menu System (Procesy, Agenci, Zadania) · Praca (Szablony, Strony, Przewodnik, Biblioteka) · Konfiguracja · Ustawienia, domyślnie otwiera Procesy", async () => {
    api();
    renderApp(<App />);
    const nav = await screen.findByRole("navigation", { name: "Menu główne" });
    expect(within(nav).getByText("XBPM")).toBeInTheDocument();
    const links = within(nav).getAllByRole("link").map((a) => a.textContent);
    expect(links).toEqual(["Procesy", "Agenci", "Zadania", "Szablony", "Strony", "Przewodnik", "Biblioteka", "Przebiegi", "Dziennik na żywo", "Wykorzystanie AI", "Skille", "Wiedza", "Usługi zewnętrzne", "Poświadczenia", "MCP", "Usługi wyzwalające", "Edycja stron", "Obiekty", "Współdzielenie", "Goście", "Ustawienia", "Użytkownicy i grupy"]);
    expect(within(nav).getByRole("heading", { name: "Konfiguracja" })).toBeInTheDocument();
    expect(await screen.findByText("Nie masz jeszcze procesów.")).toBeInTheDocument();
  });

  it("nie powtarza nazwy ekranu z menu i nie ma górnego paska", async () => {
    api();
    renderApp(<App />);
    const title = await screen.findByRole("heading", { level: 1, name: "Procesy" });
    expect(title).toHaveClass("sr-only");
    expect(screen.queryByRole("banner")).not.toBeInTheDocument();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument(); // przełączniki są w Ustawieniach
  });

  it("przechodzi między ekranami z menu", async () => {
    api();
    const user = userEvent.setup();
    renderApp(<App />);
    await user.click(await screen.findByRole("link", { name: "Agenci" }));
    expect(await screen.findByText("Nie masz jeszcze agentów.")).toBeInTheDocument();
    await user.click(await screen.findByRole("link", { name: "Ustawienia" }));
    await user.click(await screen.findByRole("tab", { name: "System" }));
    expect(await screen.findByRole("region", { name: "Wygląd" })).toBeInTheDocument();
  });

  it("dane konta są schowane na dole menu i pokazują się po kliknięciu", async () => {
    api();
    const user = userEvent.setup();
    renderApp(<App />);
    const account = await screen.findByRole("button", { name: "Konto: Administrator" });
    expect(screen.queryByTestId("current-user")).not.toBeInTheDocument();
    await user.click(account);
    expect(screen.getByTestId("current-user")).toHaveTextContent("Administrator");
    expect(screen.queryByRole("button", { name: "Wyloguj" })).not.toBeInTheDocument(); // logowanie wyłączone
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("current-user")).not.toBeInTheDocument();
  });

  it("po przejściowym błędzie /me (np. restart węzła API) pyta ponownie i pokazuje konto", async () => {
    let n = 0;
    mockApi({
      "GET /me": () => (++n === 1 ? { status: 502, json: null } : { json: ADMIN }),
      "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
      "GET /settings": () => ({ json: { items: [] } }),
      "GET /agents": () => ({ json: { items: [] } }),
      "GET /processes": () => ({ json: { items: [] } }),
      "GET /settings/claude-cli": () => ({ json: { installed: true, ready: true, version: "2.1.330", problem: null } }),
    });
    renderApp(<App />);
    expect(await screen.findByRole("button", { name: "Konto: Administrator" }, { timeout: 3000 })).toBeInTheDocument();
    expect(n).toBeGreaterThanOrEqual(2);
  });
});

describe("AuthGate", () => {
  it("po wygasłej sesji (401 na /me) od razu pokazuje logowanie, bez mignięcia powłoki aplikacji", async () => {
    mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się, aby kontynuować.", issues: [] } } }),
    });
    renderApp(<App />, { route: "/processes" });
    // bramka widzi brak sesji → od razu formularz logowania…
    expect(await screen.findByLabelText(/Login/)).toBeInTheDocument();
    // …i powłoka (menu, logo w pasku) nigdy się nie pojawiła — brak „mignięcia" ekranu aplikacji.
    expect(screen.queryByRole("navigation", { name: "Menu główne" })).toBeNull();
  });

  it("każde błędne hasło topi kolejny statek", async () => {
    mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się, aby kontynuować.", issues: [] } } }),
      "POST /auth/login": () => ({ status: 401, json: { error: { code: "auth.required", message: "Nieprawidłowy login lub hasło.", issues: [] } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes" });
    await user.type(await screen.findByLabelText(/Login/), "admin");
    await user.type(screen.getByLabelText(/Hasło/), "zle");
    await user.click(screen.getByRole("button", { name: "Zaloguj" }));
    expect(await screen.findByText("Nieprawidłowy login lub hasło.")).toBeInTheDocument();
    expect(screen.getByTestId("login-ocean")).toHaveAttribute("data-sinking", "1");
    await user.click(screen.getByRole("button", { name: "Zaloguj" }));
    await waitFor(() => expect(screen.getByTestId("login-ocean")).toHaveAttribute("data-sinking", "2"));
  });
});
