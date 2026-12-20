// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import { setThemeDefault, setThemePreference } from "@/shared/theme";
import { MySettingsPage } from "../MySettingsPage";

afterEach(() => {
  setThemePreference("default");
  setThemeDefault("light");
  localStorage.clear();
});

it("motyw: domyślny organizacji obowiązuje, dopóki użytkownik nie wybierze własnego; „Domyślny” wraca do organizacji", async () => {
  mockApi({});
  setThemeDefault("dark");
  expect(document.documentElement).toHaveClass("dark");
  renderApp(<MySettingsPage />, { route: "/account/settings" });
  expect(await screen.findByRole("radio", { name: "Domyślny" })).toBeChecked();

  await userEvent.click(screen.getByRole("radio", { name: "Jasny" }));
  await waitFor(() => expect(document.documentElement).not.toHaveClass("dark"));
  expect(localStorage.getItem("abpm.theme")).toBe("light");

  setThemeDefault("system");
  expect(document.documentElement).not.toHaveClass("dark");

  await userEvent.click(screen.getByRole("radio", { name: "Ciemny" }));
  expect(document.documentElement).toHaveClass("dark");
  await userEvent.click(screen.getByRole("radio", { name: "Domyślny" }));
  expect(localStorage.getItem("abpm.theme")).toBeNull();
});
