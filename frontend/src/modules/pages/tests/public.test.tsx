// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { newComponent } from "../pagesApi";
import { choiceOf, embedCode, grantsOf, type Publication } from "../PublicLink";

const component = (extra: object) => ({ id: "t", type: "table", title: "Terminy", object: "Termin", static: false, blocked: "", sees: ["Nazwa"], dropped: ["Pesel"], actions: ["edit"], fp: "f1", on: false, on_actions: [], changed: false, ...extra });
const state = (extra: Partial<Publication> = {}): Publication => ({
  enabled: false,
  login_required: false,
  external: false,
  origins: [],
  path: null,
  bridge: false,
  pages: [
    { id: "p1", name: "Oferta", depth: 0, published: true, included: false, components: [component({}), component({ id: "c", type: "chat", title: "Czat", object: "", blocked: "Czat z agentem nie jest dostępny publicznie.", sees: [], dropped: [], actions: [] })] },
    { id: "p2", name: "Cennik", depth: 1, published: true, included: false, components: [component({ id: "u", title: "Ceny" })] },
  ],
  ...extra,
});

describe("Strony: link publiczny", () => {
  it("za pierwszym razem tylko pokazywanie, podstrony i działania trzeba włączyć", () => {
    const s = state();
    const choice = choiceOf(s);
    expect(grantsOf(s, choice)).toEqual({ p1: { t: { fp: "f1", actions: [] } } });
    // element zmieniony po zgodzie nie zaznacza się sam
    const changed = state({ path: "/public/page/x", pages: [{ ...s.pages[0]!, included: true, components: [component({ changed: true })] }] });
    expect(grantsOf(changed, choiceOf(changed))).toEqual({ p1: {} });
    expect(embedCode("https://x/public/page/a", 'A "B"')).toBe('<iframe src="https://x/public/page/a" title="A &#34;B&#34;" style="width:100%;height:800px;border:0" loading="lazy"></iframe>');
  });

  it("włączenie pokazuje, co zobaczy gość, i zapisuje dokładnie to", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/s1": () => ({ json: { id: "s1", name: "Oferta", kind: "page", page_id: "p1", event_name: "", enabled: false, config: {} } }),
      "GET /trigger-services/s1/public": () => ({ json: state() }),
      "PUT /trigger-services/s1/public": () => ({ json: state({ enabled: true, path: "/public/page/abc", origins: ["https://firma.pl"] }) }),
      "GET /trigger-services/s1/preview/p1": () => ({ json: { page: { id: "p1", components: [{ ...newComponent("markdown", []), id: "t", title: "Terminy", text: "Lista terminów" }] } } }),
    });
    renderApp(<App />, { route: "/config/triggers/s1" });
    await user.click(await screen.findByRole("switch", { name: "Włączona" }));
    expect(screen.getByRole("group", { name: /Ikona/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Otwórz stronę" })).toHaveAttribute("href", "/config/pages/p1");
    for (const section of ["Podstawowe informacje", "Konfiguracja"]) expect(screen.getByRole("region", { name: section })).toBeInTheDocument();
    expect(screen.getByText("Czat z agentem nie jest dostępny publicznie.", { exact: false })).toBeInTheDocument();
    // podgląd strony: oczko chowa i przywraca element, a działania włącza się przy nim
    const eye = await screen.findByRole("button", { name: "Pokazuj gościom: Terminy" });
    expect(eye).toHaveAttribute("aria-pressed", "true");
    await user.click(eye);
    expect(screen.queryByRole("switch", { name: "Gość może zmieniać wskazany rekord: Terminy" })).toBeNull();
    await user.click(eye);
    await user.click(screen.getByRole("switch", { name: "Gość może zmieniać wskazany rekord: Terminy" }));
    // adresy to lista: dodanie w oknie z jednym polem, usunięcie pojedynczego
    for (const address of ["https://inna.pl", "https://Firma.pl/"]) {
      await user.click(screen.getByRole("button", { name: "Dodaj adres" }));
      await user.type(screen.getByRole("textbox", { name: "Adres strony" }), `${address}{Enter}`);
    }
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    await user.click(screen.getByRole("button", { name: /Usuń.*inna\.pl/ }));
    expect(screen.queryByText("https://inna.pl")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    const dialog = await screen.findByRole("alertdialog").catch(() => screen.getByRole("dialog"));
    expect(dialog).toHaveTextContent("zmieni rekord w obiekcie „Termin”");
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    await user.click(screen.getByRole("button", { name: "Udostępnij" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ enabled: true, login_required: false, guest_required: false, external: false, origins: ["https://firma.pl"], pages: { p1: { t: { fp: "f1", actions: ["edit"] } } } }));
    expect(await screen.findByText(`${window.location.origin}/public/page/abc`)).toBeInTheDocument();
    expect(screen.getByLabelText("Kod ramki")).toHaveTextContent("<iframe src=");
  });

  it("nowa usługa „Strona”: stronę wybiera się w oknie, nazwa bierze się ze strony, edytor stron bez usług ma tylko ten rodzaj", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: { ...ADMIN, permissions: ["object.manage"] } }),
      "GET /pages": () => ({ json: { items: [{ id: "p1", name: "Oferta", description: "" }], total: 1 } }),
      "GET /pages/p1": () => ({ json: { id: "p1", name: "Oferta" } }),
      "POST /trigger-services": () => ({ status: 201, json: { id: "s1" } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    expect(await screen.findByRole("radio", { name: "Strona" })).toBeChecked();
    expect(screen.queryByRole("radio", { name: "Webhook" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Wybierz: Strona" }));
    await user.click(await screen.findByRole("radio", { name: /Oferta/ }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: /Nazwa/ })).toHaveValue("Oferta"));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/trigger-services")?.body).toEqual({ name: "Oferta", kind: "page", event_name: "", config: { page_id: "p1" } }));
  });

  it("dostęp dla zalogowanych chowa to, co dotyczy gości, i niczego sam nie udostępnia", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/s1": () => ({ json: { id: "s1", name: "Oferta", kind: "page", page_id: "p1", event_name: "", enabled: false, config: {} } }),
      "GET /trigger-services/s1/public": () => ({ json: state() }),
      "PUT /trigger-services/s1/public": () => ({ json: state({ enabled: true, login_required: true, path: "/public/page/abc" }) }),
    });
    renderApp(<App />, { route: "/config/triggers/s1" });
    await user.click(await screen.findByRole("radio", { name: "Zalogowani w XBPM" }));
    for (const hidden of ["Twoje strony (ramka i paczka)", "Paczka na własny serwer", "Podgląd dla gości"]) expect(screen.queryByRole("region", { name: hidden })).toBeNull();
    expect(screen.getByRole("link", { name: "Uprawnienia strony" })).toHaveAttribute("href", "/config/pages/p1/share");
    await user.click(screen.getByRole("switch", { name: "Włączona" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ enabled: true, login_required: true, guest_required: false, external: false, origins: [], pages: {} }));
  });

  it("zmiana na stronie od ostatniej zgody jest widoczna na ekranie usługi", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/s1": () => ({ json: { id: "s1", name: "Oferta", kind: "page", page_id: "p1", event_name: "", enabled: true, config: {} } }),
      "GET /trigger-services/s1/public": () => ({ json: state({ path: "/public/page/abc", pages: [{ ...state().pages[0]!, included: true, components: [component({ changed: true })] }] }) }),
    });
    renderApp(<App />, { route: "/config/triggers/s1" });
    expect(await screen.findByRole("alert")).toHaveTextContent("czeka na potwierdzenie: 1");
  });

  it("uprawnienia strony: wejście z kafelka listy, użytkownicy w oknie z szukaniem", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages": () => ({ json: { items: [{ id: "p1", name: "Oferta", description: "", component_count: 1 }], total: 1 } }),
      "GET /pages/p1": () => ({ json: { id: "p1", name: "Oferta" } }),
      "GET /pages/p1/shares": () => ({ json: { users: [], roles: [] } }),
      "PUT /pages/p1/shares": () => ({ json: { users: ["u2"], roles: [] } }),
      "GET /sharing/people": () => ({ json: { items: [{ id: "u2", display_name: "Ola Kowalska", username: "ola" }], total: 1 } }),
    });
    renderApp(<App />, { route: "/config/pages" });
    await user.click(await screen.findByRole("link", { name: "Uprawnienia: Oferta" }));
    expect(screen.queryByRole("switch", { name: /Ola/ })).toBeNull();
    await user.click((await screen.findAllByRole("button", { name: /^Dodaj/ }))[0]!);
    await user.click(await screen.findByRole("switch", { name: /Ola Kowalska/ }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ users: ["u2"], roles: [] }));
  });

  it("gość widzi stronę bez menu aplikacji i czyta tylko z publicznego API", async () => {
    const calls = mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } }),
      "GET /public-pages/abc": () => ({ json: { name: "Oferta", needs_login: false, page: { id: "p1", name: "Oferta", description: "", components: [{ ...newComponent("markdown", []), id: "m", text: "Witaj gościu" }] }, nav: { crumbs: [], menu: [], targets: {} }, css: "" } }),
    });
    renderApp(<App />, { route: "/public/page/abc" });
    expect(await screen.findByText("Witaj gościu")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Oferta" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Procesy" })).toBeNull();
    expect(calls.filter((c) => c.path.startsWith("/pages"))).toEqual([]);
  });

  it("wyłączony link mówi, że strony nie ma", async () => {
    mockApi({ "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } }) });
    renderApp(<App />, { route: "/public/page/nieznany" });
    expect(await screen.findByText(/Nie ma takiej strony/)).toBeInTheDocument();
  });
});

describe("Strona dla gości z kodem", () => {
  it("najpierw ekran z kodem, potem strona z sesją w nagłówku", async () => {
    sessionStorage.clear();
    const user = userEvent.setup();
    const gate = { name: "Moje wizyty", needs_login: false, needs_guest: true, can_send: false };
    const view = { name: "Moje wizyty", needs_login: false, guest: { email: "anna@firma.test", name: "Anna" }, page: { id: "p1", name: "Moje wizyty", description: "", components: [] }, nav: { crumbs: [], menu: [], targets: {} }, css: "" };
    mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } }),
      "GET /public-pages/abc": () => ({ json: sessionStorage.getItem("xbpm.guest.abc") ? view : gate }),
      "POST /public-pages/abc/guest/login": () => ({ json: { token: "sesja" } }),
      "POST /public-pages/abc/guest/logout": () => ({ status: 204, json: null }),
    });
    renderApp(<App />, { route: "/public/page/abc" });
    await user.type(await screen.findByLabelText(/Adres e-mail/), "anna@firma.test");
    await user.type(screen.getByLabelText(/Kod dostępu/), "ABCD-EFGH");
    expect(screen.queryByRole("button", { name: "Wyślij mi kod" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wejdź" }));
    expect(await screen.findByText("Anna")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wyloguj" }));
    expect(await screen.findByLabelText(/Kod dostępu/)).toBeInTheDocument();
    expect(sessionStorage.getItem("xbpm.guest.abc")).toBeNull();
  });
});
