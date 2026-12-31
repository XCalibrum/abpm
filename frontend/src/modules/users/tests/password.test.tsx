// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { UserItem } from "../usersApi";

const ANNA: UserItem = { id: "u3", username: "anna", display_name: "Anna", email: "anna@firma.test", is_active: true, locked: false, has_password: true, source: "local", roles: ["executor"], permissions: [], custom_permissions: false };
const GUEST = { status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } };

describe("Link do ustawienia hasła", () => {
  it("pierwsze wejście bez sesji nie udaje, że sesja wygasła", async () => {
    mockApi({ "GET /me": () => GUEST, "GET /auth/status": () => ({ json: { auth_enabled: true } }) });
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByLabelText(/Login/)).toBeInTheDocument();
    expect(screen.queryByText(/Sesja wygasła/)).not.toBeInTheDocument();
  });

  it("działa bez logowania, sprawdza zgodność haseł i zapisuje nowe", async () => {
    const calls = mockApi({
      "GET /me": () => GUEST,
      "POST /auth/password-link/check": () => ({ json: { login: "anna@firma.test" } }),
      "POST /auth/password-link/use": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/public/password#tajny-token-123" });
    expect(await screen.findByText("Konto: anna@firma.test")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Nowe hasło/), "Zupelnie-Nowe#5");
    await user.type(screen.getByLabelText(/Powtórz/), "inne");
    await user.click(screen.getByRole("button", { name: "Zapisz hasło" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Hasła nie są takie same.");
    await user.clear(screen.getByLabelText(/Powtórz/));
    await user.type(screen.getByLabelText(/Powtórz/), "Zupelnie-Nowe#5");
    await user.click(screen.getByRole("button", { name: "Zapisz hasło" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Hasło ustawione");
    expect(calls.find((c) => c.path === "/auth/password-link/use")?.body).toEqual({ token: "tajny-token-123", new_password: "Zupelnie-Nowe#5" });
  });

  it("zużyty link pokazuje powód i pozwala poprosić o nowy", async () => {
    const calls = mockApi({
      "GET /me": () => GUEST,
      "GET /auth/status": () => ({ json: { auth_enabled: true, password_reset: true } }),
      "POST /auth/password-link/check": () => ({ status: 400, json: { error: { code: "auth.link_invalid", message: "Link wygasł albo został już użyty. Poproś o nowy.", issues: [] } } }),
      "POST /auth/forgot": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/public/password#stary-token-123" });
    expect(await screen.findByRole("alert")).toHaveTextContent("Link wygasł");
    await user.type(await screen.findByLabelText(/Login lub e-mail/), "anna@firma.test");
    await user.click(screen.getByRole("button", { name: "Wyślij link" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Jeśli to konto istnieje");
    expect(calls.find((c) => c.path === "/auth/forgot")?.body).toEqual({ login: "anna@firma.test", locale: "pl" });
  });

  it("ekran logowania prowadzi do prośby o link tylko, gdy administrator na to pozwolił", async () => {
    mockApi({ "GET /me": () => GUEST, "GET /auth/status": () => ({ json: { auth_enabled: true, password_reset: true } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/tasks" });
    await user.click(await screen.findByRole("link", { name: "Nie pamiętasz hasła?" }));
    expect(await screen.findByRole("region", { name: "Nowe hasło" })).toBeInTheDocument();
  });

  it("strona hasła ma morze i ośmiornicę jak logowanie, a ośmiornica reaguje na fokus", async () => {
    mockApi({ "GET /me": () => GUEST, "GET /auth/status": () => ({ json: { auth_enabled: true, password_reset: true } }) });
    const user = userEvent.setup();
    const { container } = renderApp(<App />, { route: "/public/password" });
    expect(screen.getByTestId("login-ocean")).toBeInTheDocument();
    const octo = container.querySelector(".login-octo");
    expect(octo).not.toBeNull();
    expect(octo).toHaveAttribute("data-mood", "idle");
    await user.type(await screen.findByLabelText(/Login lub e-mail/), "anna@firma.test");
    expect(octo).toHaveAttribute("data-mood", "look-down");
  });
});

function admin(extra: Record<string, Handler> = {}) {
  let current = ANNA;
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /user-options": () => ({ json: { mail_ready: true, domain: "firma.test" } }),
    "GET /users/u3": () => ({ json: current }),
    "GET /permissions": () => ({ json: { groups: [] } }),
    "PATCH /users/u3": () => {
      current = { ...current, source: "domain", domain: "firma.test" };
      return { json: current };
    },
    ...extra,
  });
}

describe("Konto z e-mailem", () => {
  it("nowe konto z samym adresem dostaje link e-mailem", async () => {
    const calls = admin({ "POST /users": () => ({ status: 201, json: { ...ANNA, link_sent: true } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/users/new" });
    await user.type(await screen.findByLabelText(/Adres e-mail/), "anna@firma.test");
    expect(await screen.findByRole("switch", { name: /Wyślij e-mail/ })).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ username: "", display_name: "", roles: ["executor"], email: "anna@firma.test", send_link: true }));
    expect(await screen.findByText(/wysłany na anna@firma\.test/)).toBeInTheDocument();
  });

  it("wysyła link i wymusza logowanie domenowe dopiero po potwierdzeniu", async () => {
    const calls = admin({ "POST /users/u3/password-link": () => ({ status: 204 }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/users/u3" });
    await user.click(await screen.findByRole("button", { name: "Wyślij link do hasła" }));
    expect(await screen.findByText(/wysłany na anna@firma\.test/)).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: "Tylko logowanie domenowe" }));
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Włącz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ domain_only: true }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Wyślij link do hasła" })).not.toBeInTheDocument());
  });
});
