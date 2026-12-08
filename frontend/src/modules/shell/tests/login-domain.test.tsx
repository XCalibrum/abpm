// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { LoginPage } from "../LoginPage";

afterEach(() => {
  document.cookie = "abpm_login_page=; path=/; max-age=0";
});

const UNAUTHORIZED = { status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } };

it("bez domeny nie ma drugiej strony", async () => {
  const calls = mockApi({ "GET /me": () => UNAUTHORIZED, "GET /auth/status": () => ({ json: { auth_enabled: true } }) });
  renderApp(<LoginPage />);
  await waitFor(() => expect(calls.some((c) => c.path === "/auth/status")).toBe(true));
  expect(screen.queryByRole("button", { name: "Konto domenowe" })).toBeNull();
  expect(screen.queryByTestId("login-domain")).toBeNull();
});

it("przewija na stronę domeny i wysyła hasło z flagą domeny", async () => {
  const calls = mockApi({
    "GET /me": () => UNAUTHORIZED,
    "GET /auth/status": () => ({ json: { auth_enabled: true, domain: "firma.test" } }),
    "POST /auth/login": () => ({ json: { ...ADMIN, auth_enabled: true, source: "domain" } }),
  });
  renderApp(<LoginPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Konto domenowe" }));
  const page = within(screen.getByTestId("login-domain"));
  expect(screen.getByTestId("login-domain")).toHaveAttribute("data-active");
  expect(screen.getByTestId("login-local")).not.toHaveAttribute("data-active");
  expect(page.getByRole("heading", { name: "XBPM, domena firma.test" })).toBeInTheDocument();
  expect(document.querySelectorAll(".login-creature")).toHaveLength(18); // jedna ławica dla obu stron
  await userEvent.type(page.getByLabelText(/Login/), "jan");
  await userEvent.type(page.getByLabelText(/Hasło/), "tajne-haslo");
  await userEvent.click(page.getByRole("button", { name: "Zaloguj" }));
  await waitFor(() => expect(calls.find((c) => c.path === "/auth/login")?.body).toEqual({ username: "jan", password: "tajne-haslo", domain: true }));
  expect(screen.getByRole("button", { name: "Konto lokalne" })).toBeInTheDocument();
});

it("pamięta ostatnią stronę w ciasteczku i po ponownym wejściu otwiera ją od razu", async () => {
  mockApi({ "GET /me": () => UNAUTHORIZED, "GET /auth/status": () => ({ json: { auth_enabled: true, domain: "firma.test" } }) });
  const first = renderApp(<LoginPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Konto domenowe" }));
  expect(document.cookie).toContain("abpm_login_page=domain");
  first.unmount();

  renderApp(<LoginPage />);
  expect(screen.queryByTestId("login-local")).toBeNull(); // bez mignięcia stroną lokalną
  expect(await screen.findByTestId("login-domain")).toHaveAttribute("data-active");
});
