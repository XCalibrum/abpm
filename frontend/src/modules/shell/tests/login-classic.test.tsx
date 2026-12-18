// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { LoginPage } from "../LoginPage";
import { setLook } from "@/shared/look";

afterEach(() => {
  setLook("sea");
  localStorage.clear();
});

const UNAUTHORIZED = { status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } };

it("styl klasyczny: karta bez morza, przełącznik konta domenowego i logowanie z flagą domeny", async () => {
  setLook("neuro");
  const calls = mockApi({
    "GET /me": () => UNAUTHORIZED,
    "GET /auth/status": () => ({ json: { auth_enabled: true, domain: "firma.test" } }),
    "POST /auth/login": () => ({ json: { ...ADMIN, auth_enabled: true, source: "domain" } }),
  });
  renderApp(<LoginPage />);
  expect(await screen.findByTestId("login-classic")).toBeInTheDocument();
  expect(screen.queryByTestId("login-ocean")).toBeNull();
  await userEvent.click(await screen.findByRole("radio", { name: "Konto domenowe" }));
  expect(screen.getByRole("heading", { name: /XBPM.*domena firma.test/ })).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText(/Login/), "jan");
  await userEvent.type(screen.getByLabelText(/Hasło/), "tajne-haslo");
  await userEvent.click(screen.getByRole("button", { name: "Zaloguj" }));
  await waitFor(() => expect(calls.find((c) => c.path === "/auth/login")?.body).toEqual({ username: "jan", password: "tajne-haslo", domain: true }));
});

it("domyślnie zostaje morze", async () => {
  mockApi({ "GET /me": () => UNAUTHORIZED, "GET /auth/status": () => ({ json: { auth_enabled: true } }), "GET /settings/public": () => ({ json: { look: "sea" } }) });
  renderApp(<LoginPage />);
  await waitFor(() => expect(screen.getAllByTestId("login-ocean")).toHaveLength(1));
  expect(screen.queryByTestId("login-classic")).toBeNull();
});

it("styl klasyczny: „Nie pamiętasz hasła?” jest zawsze, bez poczty pokazuje wskazówkę, z pocztą prowadzi do resetu", async () => {
  setLook("neuro");
  mockApi({ "GET /me": () => UNAUTHORIZED, "GET /auth/status": () => ({ json: { auth_enabled: true } }) });
  const first = renderApp(<LoginPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Nie pamiętasz hasła?" }));
  expect(screen.getByRole("note")).toHaveTextContent("Poproś administratora");
  first.unmount();
  mockApi({ "GET /me": () => UNAUTHORIZED, "GET /auth/status": () => ({ json: { auth_enabled: true, password_reset: true } }) });
  renderApp(<LoginPage />);
  expect(await screen.findByRole("link", { name: "Nie pamiętasz hasła?" })).toHaveAttribute("href", "/public/password");
});
