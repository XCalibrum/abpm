// SPDX-License-Identifier: LicenseRef-ABPM
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { codeFromHash, staysInKiosk } from "../KioskPage";
import { newComponent } from "../pagesApi";

const NO_SESSION = () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } });
const UNPAIRED = () => ({ status: 401, json: { error: { code: "kiosk.unpaired", message: "To urządzenie nie jest połączone.", issues: [] } } });
const view = (idle: number) => ({
  json: {
    name: "Salka",
    needs_login: false,
    page: { id: "p1", name: "Salka", description: "", components: [{ ...newComponent("markdown", []), id: "m", text: "Wolne od 12 [dalej](https://example.com/x)" }] },
    nav: { crumbs: [], menu: [], targets: {} },
    css: "",
    device: { name: "Recepcja", idle_seconds: idle, refresh_seconds: 60 },
  },
});
const MANIFEST = () => ({ json: { name: "Salka", icons: [{ src: "/icons/icon-512.png" }] } });

afterEach(() => vi.useRealTimers());

describe("Kiosk", () => {
  it("czyta kod tylko z poprawnego zapisu i nie wypuszcza poza swój adres", () => {
    expect(codeFromHash("#kod=abcd-efgh")).toBe("ABCD-EFGH");
    expect(codeFromHash("#cos")).toBe("");
    const a = (href: string, target = "") => Object.assign(document.createElement("a"), { href, target });
    expect(staysInKiosk(a("/kiosk/s1/p2"), "s1")).toBe(true);
    for (const bad of [a("/processes"), a("/kiosk/inny/"), a("https://example.com/kiosk/s1/"), a("/kiosk/s1/", "_blank")]) expect(staysInKiosk(bad, "s1")).toBe(false);
  });

  it("niepołączone urządzenie paruje się kodem z linku i pokazuje stronę bez menu", async () => {
    const user = userEvent.setup();
    let paired = false;
    const calls = mockApi({
      "GET /me": NO_SESSION,
      "GET /kiosk/s1/manifest.webmanifest": MANIFEST,
      "GET /kiosk/s1": () => (paired ? view(60) : UNPAIRED()),
      "POST /kiosk/pair": () => {
        paired = true;
        return { json: { slug: "s1" } };
      },
    });
    renderApp(<App />, { route: "/kiosk/s1/#kod=ABCD-EFGH" });
    expect(await screen.findByRole("textbox", { name: /Kod z XBPM/ })).toHaveValue("ABCD-EFGH");
    await user.click(screen.getByRole("button", { name: "Połącz" }));
    expect(await screen.findByText(/Wolne od 12/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/kiosk/pair")?.body).toEqual({ code: "ABCD-EFGH" });
    expect(screen.queryByRole("link", { name: "Procesy" })).toBeNull();
    expect(document.querySelector('link[rel="manifest"]')?.getAttribute("href")).toBe("/api/kiosk/s1/manifest.webmanifest");
  });

  it("odwołanie zabiera stronę przy najbliższym sprawdzeniu, a brak sieci ma komunikat i sam mija", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let mode: "ok" | "off" | "revoked" = "ok";
    mockApi({
      "GET /me": NO_SESSION,
      "GET /kiosk/s1/manifest.webmanifest": MANIFEST,
      "GET /kiosk/s1": () => {
        if (mode === "off") throw new TypeError("Failed to fetch");
        return mode === "revoked" ? UNPAIRED() : view(5);
      },
    });
    renderApp(<App />, { route: "/kiosk/s1/" });
    expect(await screen.findByText(/Wolne od 12/)).toBeInTheDocument();

    mode = "off";
    await act(() => vi.advanceTimersByTimeAsync(21_000));
    expect(await screen.findByRole("alert")).toHaveTextContent("Brak połączenia z siecią");
    mode = "ok";
    await act(() => vi.advanceTimersByTimeAsync(5_000));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());

    mode = "revoked";
    await act(() => vi.advanceTimersByTimeAsync(21_000));
    expect(await screen.findByRole("textbox", { name: /Kod z XBPM/ })).toBeInTheDocument();
    expect(screen.queryByText(/Wolne od 12/)).toBeNull();
  });
});

describe("Urządzenia strony", () => {
  it("nowe urządzenie dostaje kod, link i kod QR", async () => {
    const user = userEvent.setup();
    const device = { id: "d1", name: "Recepcja", idle_seconds: 60, refresh_seconds: 60, paired: false, paired_at: null, last_seen_at: null, code_expires_at: "2999-01-01T10:00:00Z" };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /trigger-services/p1/devices": () => ({ json: { ...device, slug: "s1", code: "ABCD-EFGH" } }),
      "GET /trigger-services/p1/devices?limit=1": () => ({ json: { page: "Salka", published: true, consent: true, slug: "s1", icon: "x", items: [], total: 1 } }),
      "GET /trigger-services/p1/devices/d1": () => ({ json: { ...device, slug: "s1" } }),
    });
    renderApp(<App />, { route: "/config/triggers/p1/devices/new" });
    await user.type(await screen.findByRole("textbox", { name: /Nazwa urządzenia/ }), "Recepcja");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(await screen.findByText("ABCD-EFGH")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Kod QR/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Link z kodem")).toHaveTextContent(`${window.location.origin}/kiosk/s1/#kod=ABCD-EFGH`);
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Recepcja", idle_seconds: 60, refresh_seconds: 60 });
  });
});
