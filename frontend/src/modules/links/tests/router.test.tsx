// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, Route, Routes, useLocation, useSearchParams } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { CurrentUserProvider } from "@/modules/shell";
import { setLocale } from "@/shared/i18n";
import { ADMIN, mockApi } from "@/test/utils";
import { SentenceRouter } from "../SentenceRouter";

const ID = "3f2a91c4-0000-4000-8000-000000000001";
const ITEM = { id: ID, kind: "process", name: "Urlopy i nieobecności", short: "3f2a91c4", editable: true, parents: {} };
const SLUG = "urlopy-i-nieobecnosci-3f2a91c4";

function Screen() {
  const { pathname, search } = useLocation();
  const [, setParams] = useSearchParams();
  return (
    <>
      <p data-testid="where">{pathname + search}</p>
      <Link to={`/processes/${ID}`}>proces</Link>
      <button onClick={() => setParams({ tab: "calls" }, { replace: true })}>wywołania</button>
      <button onClick={() => setParams({})}>pierwsza</button>
    </>
  );
}

function open(address: string) {
  window.history.replaceState(null, "", address);
  return render(
    <CurrentUserProvider>
      <SentenceRouter>
        <Routes>
          <Route path="*" element={<Screen />} />
        </Routes>
      </SentenceRouter>
    </CurrentUserProvider>,
  );
}

const address = () => window.location.pathname + window.location.search + window.location.hash;
const where = () => screen.getByTestId("where").textContent;

beforeEach(() => {
  setLocale("pl");
});
afterEach(() => {
  setLocale("pl");
  window.history.replaceState(null, "", "/");
});

const api = (extra: Parameters<typeof mockApi>[0] = {}) =>
  mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /links": (_b, _i, url) => ({ json: { items: Object.fromEntries(url.searchParams.getAll("ref").map((ref) => [ref, ITEM])) } }),
    "GET /links/process/3f2a91c4": () => ({ json: ITEM }),
    ...extra,
  });

describe("SentenceRouter", () => {
  it("stary adres zamienia na zdanie bez nowego wpisu, a aplikacja widzi ścieżkę kanoniczną", async () => {
    api();
    const before = window.history.length;
    open(`/processes/${ID}?tab=a#x`);
    await screen.findByTestId("where");
    await expect.poll(address).toBe(`/edytuje/proces/${SLUG}/zakladka/a#x`);
    expect(where()).toBe(`/processes/${ID}?tab=a`);
    expect(window.history.length).toBe(before);
    expect(screen.getByRole("link", { name: "proces" })).toHaveAttribute("href", `/edytuje/proces/${SLUG}`);
  });

  it("wybór zakładki jest częścią zdania, a aplikacja dalej widzi parametr", async () => {
    api();
    open("/usage?tab=user");
    await expect.poll(address).toBe("/przegladam/zuzycie/zakladka/uzytkownik");
    expect(where()).toBe("/usage?tab=user");
    act(() => setLocale("en"));
    await expect.poll(address).toBe("/browsing/usage/tab/user");
    expect(where()).toBe("/usage?tab=user");
  });

  it("przełączanie zakładek zmienia adres, a „wstecz” wraca do poprzedniej", async () => {
    api();
    open("/przegladam/zuzycie/zakladka/uzytkownik");
    await userEvent.click(await screen.findByRole("button", { name: "wywołania" }));
    await expect.poll(address).toBe("/przegladam/zuzycie/zakladka/wywolania");
    expect(where()).toBe("/usage?tab=calls");
    await userEvent.click(screen.getByRole("button", { name: "pierwsza" }));
    await expect.poll(address).toBe("/przegladam/zuzycie");
    expect(where()).toBe("/usage");
    act(() => window.history.back());
    await expect.poll(where).toBe("/usage?tab=calls");
    expect(address()).toBe("/przegladam/zuzycie/zakladka/wywolania");
  });

  it("po zmianie języka przerysowuje adres i odnośniki", async () => {
    api();
    open(`/processes/${ID}`);
    await expect.poll(address).toBe(`/edytuje/proces/${SLUG}`);
    act(() => setLocale("en"));
    await expect.poll(address).toBe(`/editing/process/${SLUG}`);
    expect(screen.getByRole("link", { name: "proces" })).toHaveAttribute("href", `/editing/process/${SLUG}`);
  });

  it("skrót z adresu rozwiązuje serwer", async () => {
    const calls = api();
    open(`/editing/process/dawna-nazwa-3f2a91c4`);
    await expect.poll(where).toBe(`/processes/${ID}`);
    await expect.poll(address).toBe(`/edytuje/proces/${SLUG}`);
    expect(calls.map((c) => c.path)).toContain("/links/process/3f2a91c4");
  });

  it("nieznany albo niedostępny skrót daje ekran braku strony i nie zmienia adresu", async () => {
    api();
    open("/edytuje/proces/cos-99999999");
    await expect.poll(() => screen.queryByTestId("where")?.textContent).toBe("/__missing");
    expect(address()).toBe("/edytuje/proces/cos-99999999");
  });

  it("odnośnik dodaje wpis ze zdaniem, a „wstecz” wraca", async () => {
    api();
    open("/przegladam/procesy");
    const link = await screen.findByRole("link", { name: "proces" });
    await expect.poll(() => link.getAttribute("href")).toBe(`/edytuje/proces/${SLUG}`);
    await userEvent.click(link);
    expect(address()).toBe(`/edytuje/proces/${SLUG}`);
    act(() => window.history.back());
    await expect.poll(where).toBe("/processes");
  });
});
