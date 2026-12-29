// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { PublicAddonPage } from "../PublicAddonPage";
import * as loader from "../publicLoader";

afterEach(() => vi.restoreAllMocks());

const open = () =>
  render(
    <MemoryRouter initialEntries={["/public/x/demo/abcdefghijklmnop"]}>
      <Routes>
        <Route path="public/x/:addonId/:token" element={<PublicAddonPage />} />
      </Routes>
    </MemoryRouter>,
  );

test("strona dodatku dostaje adres API z tokenem i sprząta po sobie", async () => {
  const cleanup = vi.fn();
  const mount = vi.fn((el: HTMLElement) => {
    el.textContent = "Rozmowa";
    return cleanup;
  });
  const load = vi.spyOn(loader, "loadPublic").mockResolvedValue({ mount });
  const view = open();
  expect(await screen.findByText("Rozmowa")).toBeInTheDocument();
  expect(load).toHaveBeenCalledWith("/api/public-x/demo/public.js");
  expect(mount.mock.calls[0]).toEqual([expect.anything(), { api: "/api/public-x/demo/abcdefghijklmnop", token: "abcdefghijklmnop", locale: "pl" }]);
  view.unmount();
  expect(cleanup).toHaveBeenCalled();
});

test("brak strony pokazuje komunikat", async () => {
  vi.spyOn(loader, "loadPublic").mockRejectedValue(new Error("404"));
  open();
  await waitFor(() => expect(screen.getByText("Nie ma takiej strony.")).toBeInTheDocument());
});
