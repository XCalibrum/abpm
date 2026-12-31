// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { leaveTo } from "../leaveTo";
import { ADMIN, mockApi, renderApp, type Handler, saveForm } from "@/test/utils";
import { toPayload } from "../CredentialForm";

vi.mock("../leaveTo", () => ({ leaveTo: vi.fn() }));

const JIRA = { id: "c1", name: "Jira produkcja", kind: "api_key", meta: { location: "header", name: "X-API-Key" }, has_secret: true, created_at: "2026-11-22T10:00:00Z", rotated_at: null, used_by: ["usługa „Jira”"] };

function api(list: unknown[], extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /credentials?limit=100": () => ({ json: { items: list, total: list.length } }),
    "GET /credentials/c1": () => ({ json: JIRA }),
    ...extra,
  });
}

describe("Poświadczenia", () => {
  it("logowanie w przeglądarce: sam adres przenosi do dostawcy, dane klienta dopiero gdy serwer ich wymaga", async () => {
    let asked = 0;
    const calls = api([], {
      "POST /credentials/oauth/start": () =>
        asked++ === 0
          ? { status: 400, json: { error: { code: "credential.oauth_client_required", message: "Zarejestruj XBPM u dostawcy.", issues: [] } } }
          : { json: { authorize_url: "https://login.example/authorize?state=s" } },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "CRM");
    await user.click(screen.getByRole("radio", { name: "Logowanie w przeglądarce" }));
    await user.type(screen.getByLabelText(/Adres systemu/), "https://crm.example");
    expect(screen.queryByLabelText(/Identyfikator klienta/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zaloguj i połącz" }));
    await user.type(await screen.findByLabelText(/Identyfikator klienta/), "xbpm-1");
    await user.click(screen.getByRole("button", { name: "Zaloguj i połącz" }));
    await waitFor(() => expect(leaveTo).toHaveBeenCalledWith("https://login.example/authorize?state=s"));
    expect(calls.filter((c) => c.path === "/credentials/oauth/start").at(-1)?.body).toMatchObject({ name: "CRM", url: "https://crm.example", client_id: "xbpm-1" });
  });

  it("logowanie w przeglądarce z własną aplikacją: bez adresu systemu, z adresem powrotu do wpisania u dostawcy", async () => {
    const calls = api([], { "POST /credentials/oauth/start": () => ({ json: { authorize_url: "https://login.example/authorize?state=o" } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Meta Ads");
    await user.click(screen.getByRole("radio", { name: "Logowanie w przeglądarce" }));
    await user.click(screen.getByRole("radio", { name: "Własna aplikacja u dostawcy" }));
    expect(screen.queryByLabelText(/Adres systemu/)).not.toBeInTheDocument();
    expect(screen.getByText(/\/api\/credentials\/oauth\/callback/)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Adres logowania/), "https://www.facebook.com/v21.0/dialog/oauth");
    await user.type(screen.getByLabelText(/Adres pobierania tokenu/), "https://graph.facebook.com/v21.0/oauth/access_token");
    await user.type(screen.getByLabelText(/Identyfikator klienta/), "123");
    await user.click(screen.getByRole("button", { name: "Zaloguj i połącz" }));
    await waitFor(() => expect(leaveTo).toHaveBeenCalledWith("https://login.example/authorize?state=o"));
    expect(calls.filter((c) => c.path === "/credentials/oauth/start").at(-1)?.body).toMatchObject({ client_id: "123", token_url: "https://graph.facebook.com/v21.0/oauth/access_token" });
  });

  it("zapisane logowanie pozwala podmienić identyfikator i sekret klienta, a logowanie idzie z nowymi", async () => {
    const done = { id: "c3", name: "Meta Ads", kind: "oauth2_browser", meta: { resource_url: "https://graph.facebook.com/v21.0/oauth/access_token", authorization_url: "https://www.facebook.com/v21.0/dialog/oauth", token_url: "https://graph.facebook.com/v21.0/oauth/access_token" }, has_secret: true, created_at: "2026-12-15T10:00:00Z", rotated_at: null, used_by: [] };
    const calls = api([done], {
      "GET /credentials/c3": () => ({ json: done }),
      "POST /credentials/c3/oauth/start": () => ({ json: { authorize_url: "https://login.example/authorize?state=n" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/c3" });
    await user.type(await screen.findByLabelText(/Identyfikator klienta/), "nowy-1");
    await user.type(screen.getByLabelText(/Sekret klienta/), "sekret-2");
    await user.click(screen.getByRole("button", { name: "Zapisz i zaloguj ponownie" }));
    await waitFor(() => expect(leaveTo).toHaveBeenCalledWith("https://login.example/authorize?state=n"));
    expect(calls.filter((c) => c.path === "/credentials/c3/oauth/start").at(-1)?.body).toMatchObject({ client_id: "nowy-1", client_secret: "sekret-2" });
  });

  it("szablon z pliku bez sekretu ma na liście znak wymaganej autoryzacji, a logowanie bierze klienta z formularza", async () => {
    const template = { id: "c2", name: "Google Ads", kind: "oauth2_browser", meta: { resource_url: "https://googleads.googleapis.com", token_url: "https://oauth2.googleapis.com/token" }, has_secret: false, created_at: "2026-12-15T10:00:00Z", rotated_at: null, used_by: [] };
    const calls = api([JIRA, template], {
      "GET /credentials/c2": () => ({ json: template }),
      "POST /credentials/c2/oauth/start": () => ({ json: { authorize_url: "https://login.example/authorize?state=t" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    expect(await screen.findAllByText("Wymaga autoryzacji")).toHaveLength(1);
    await user.click(screen.getByRole("link", { name: /^Google Ads/ }));
    await user.type(await screen.findByLabelText(/Identyfikator klienta/), "app-7");
    await user.click(screen.getByRole("button", { name: "Zaloguj i połącz" }));
    await waitFor(() => expect(leaveTo).toHaveBeenCalledWith("https://login.example/authorize?state=t"));
    expect(calls.filter((c) => c.path === "/credentials/c2/oauth/start").at(-1)?.body).toMatchObject({ client_id: "app-7" });
  });

  it("filtr „Pokaz tylko wymagające autoryzacji” zostawia tylko poświadczenia bez sekretu", async () => {
    const needsAuth = { ...JIRA, id: "c2", name: "Google Ads", kind: "oauth2_browser", meta: {}, has_secret: false, used_by: [] };
    api([JIRA, needsAuth]);
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    expect(await screen.findByText("Jira produkcja")).toBeInTheDocument();
    expect(screen.getByText("Google Ads")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Filtry/ }));
    await user.click(screen.getByRole("switch", { name: "Pokaz tylko wymagające autoryzacji" }));
    expect(screen.queryByText("Jira produkcja")).not.toBeInTheDocument();
    expect(screen.getByText("Google Ads")).toBeInTheDocument();
    expect(screen.getByText("Wymaga autoryzacji")).toBeInTheDocument();
  });

  it("filtr „Rodzaj” pokazuje poświadczenia wybranego rodzaju, także z folderów", async () => {
    const token = { ...JIRA, id: "c2", name: "Token CRM", kind: "bearer", used_by: [], folder_id: "f1" };
    api([JIRA, token], { "GET /folders?scope=credentials": () => ({ json: { items: [{ id: "f1", name: "Integracje", parent_id: null }] } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    expect(await screen.findByText("Jira produkcja")).toBeInTheDocument();
    expect(screen.queryByText("Token CRM")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Filtry/ }));
    const group = screen.getByRole("group", { name: "Rodzaj" });
    expect(within(group).getAllByRole("button")).toHaveLength(3);
    await user.click(within(group).getAllByRole("button")[2]!);
    expect(screen.getByText("Token CRM")).toBeInTheDocument();
    expect(screen.queryByText("Jira produkcja")).not.toBeInTheDocument();
    await user.click(within(group).getByRole("button", { name: "Wszystkie rodzaje" }));
    expect(screen.getByText("Jira produkcja")).toBeInTheDocument();
  });

  it("pokazuje miejsca użycia na liście i w szczegółach", async () => {
    api([JIRA]);
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    expect(await screen.findByText("Używane przez: 1")).toBeInTheDocument();
    expect(screen.getByText("usługa „Jira”")).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: /^Jira produkcja/ }));
    const table = await screen.findByRole("table", { name: "Używane przez" });
    expect(within(table).getByText("Jira")).toBeInTheDocument();
    expect(within(table).getByText("usługa")).toBeInTheDocument();
  });

  it("przy wielu miejscach użycia kafelek pokazuje licznik i kilka nazw, a szczegóły stronicują", async () => {
    const many = { ...JIRA, used_by: Array.from({ length: 100 }, (_, i) => `usługa „App ${String(i).padStart(3, "0")}”`) };
    api([many], { "GET /credentials/c1": () => ({ json: many }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    expect(await screen.findByText("Używane przez: 100")).toBeInTheDocument();
    expect(screen.getByText(/i jeszcze 97/)).toBeInTheDocument();
    expect(screen.queryByText(/App 050/)).toBeNull();
    await user.click(screen.getByRole("link", { name: /^Jira produkcja/ }));
    const table = await screen.findByRole("table", { name: "Używane przez" });
    expect(within(table).getAllByRole("row")).toHaveLength(11);
  });

  it("kafelek i szczegóły pokazują, kto utworzył i kto ostatnio zmienił", async () => {
    const audited = { ...JIRA, created_by: { id: "u1", name: "Jan Kowalski" }, updated_by: { id: "u2", name: "Anna Nowak" }, updated_at: "2026-11-23T10:00:00Z" };
    api([audited], { "GET /credentials/c1": () => ({ json: audited }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    expect(await screen.findByText(/Utworzył: Jan Kowalski/)).toBeInTheDocument();
    expect(screen.getByText(/Zmienił: Anna Nowak/)).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: /^Jira produkcja/ }));
    const info = await screen.findByRole("region", { name: "Informacje" });
    expect(within(info).getByText(/Anna Nowak/)).toBeInTheDocument();
  });

  it("dodanie to podwidok z breadcrumbem; zapis wraca do listy", async () => {
    const items: unknown[] = [];
    const calls = api(items, {
      "POST /credentials": (body) => {
        items.push({ ...JIRA, name: (body as { name: string }).name });
        return { status: 201, json: JIRA };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    expect(await screen.findByText("Nie zapisano jeszcze poświadczeń.")).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Dodaj poświadczenie" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const crumbs = screen.getByRole("navigation", { name: "Ścieżka" });
    expect(within(crumbs).getByRole("link", { name: "Poświadczenia" })).toHaveAttribute("href", "/config/credentials");
    expect(screen.getByRole("heading", { level: 1, name: "Dodaj poświadczenie" })).toBeVisible();

    await user.type(screen.getByLabelText(/Nazwa/), "Jira produkcja");
    await user.type(screen.getByLabelText(/Klucz \*/), "sekret-123");
    expect(screen.queryByLabelText(/Nazwa nagłówka/)).not.toBeInTheDocument(); // tylko widok zaawansowany
    await saveForm(user);
    expect(await screen.findByText("Jira produkcja")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Jira produkcja", kind: "api_key", secret: { value: "sekret-123" }, meta: {} });
  });

  it("„Anuluj” i breadcrumb wracają do listy bez zapisu", async () => {
    const calls = api([JIRA]);
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/new" });
    await user.click(await screen.findByRole("link", { name: "Anuluj" }));
    expect(await screen.findByText("Jira produkcja")).toBeInTheDocument();
    expect(calls.some((c) => c.method !== "GET")).toBe(false);
  });

  it("zmiana rodzaju pokazuje właściwe pola (login i hasło)", async () => {
    api([]);
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/new" });
    await user.click(await screen.findByRole("radio", { name: "Login i hasło" }));
    expect(screen.getByLabelText(/Login/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Hasło/)).toHaveAttribute("type", "password");
  });

  it("błędy walidacji z serwera pokazują się przy polach", async () => {
    api([], {
      "POST /credentials": () => ({
        status: 422,
        json: { error: { code: "validation_failed", message: "Popraw dane poświadczenia.", issues: [{ code: "credential.required", message: "Uzupełnij pole „value”.", path: "secret.value" }] } },
      }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "X");
    await saveForm(user);
    expect(await screen.findByText("Uzupełnij pole „value”.")).toBeInTheDocument();
  });

  it("edycja (klik w wiersz) zmienia nazwę bez wysyłania pustego sekretu", async () => {
    const calls = api([JIRA], { "PATCH /credentials/c1": () => ({ json: { ...JIRA, name: "Jira test" } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    await user.click(await screen.findByRole("link", { name: /^Jira produkcja/ }));
    const name = await screen.findByLabelText(/Nazwa/);
    await waitFor(() => expect(name).toHaveValue("Jira produkcja"));
    expect(screen.getByRole("heading", { level: 1, name: "Jira produkcja" })).toBeInTheDocument();
    await user.clear(name);
    await user.type(name, "Jira test");
    await saveForm(user);
    await waitFor(() => expect(calls.filter((c) => c.method !== "GET").map((c) => `${c.method} ${c.path}`)).toEqual(["PATCH /credentials/c1"]));
  });

  it("sekret nie zapisuje się sam: idzie dopiero po „Zmień dane logowania”", async () => {
    const calls = api([JIRA], { "PUT /credentials/c1/secret": () => ({ json: JIRA }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/c1" });
    await waitFor(() => expect(screen.getByLabelText(/Nazwa/)).toHaveValue("Jira produkcja"));
    expect(screen.queryByRole("button", { name: "Zmień dane logowania" })).not.toBeInTheDocument();
    await user.type(document.querySelector<HTMLInputElement>('input[type="password"]')!, "nowy-sekret");
    await user.tab();
    await new Promise((r) => setTimeout(r, 600));
    expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Zmień dane logowania" }));
    await waitFor(() => expect(calls.filter((c) => c.method !== "GET").map((c) => `${c.method} ${c.path}`)).toEqual(["PUT /credentials/c1/secret"]));
  });

  it("usunięcie (w nagłówku poświadczenia) używanego poświadczenia pokazuje powód", async () => {
    api([JIRA], {
      "DELETE /credentials/c1": () => ({ status: 409, json: { error: { code: "credential.in_use", message: "To poświadczenie jest używane: Jira.", issues: [] } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials" });
    await user.click(await screen.findByRole("link", { name: /^Jira produkcja/ }));
    await user.click(await screen.findByRole("button", { name: "Usuń: Jira produkcja" }));
    const confirm = await screen.findByRole("dialog", { name: "Usunąć poświadczenie?" });
    await user.click(within(confirm).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(screen.getAllByRole("alert").map((a) => a.textContent).join(" ")).toContain("To poświadczenie jest używane: Jira."));
  });

  describe("foldery", () => {
    const dt = () => {
      const store: Record<string, string> = {};
      return { setData: (k: string, v: string) => (store[k] = v), getData: (k: string) => store[k] ?? "", effectAllowed: "" };
    };
    const FOLDER = { id: "f1", name: "Produkcja", parent_id: null, scope: "credentials" };

    it("przeciągnięcie poświadczenia na folder przenosi je; lista pyta o foldery tego rodzaju", async () => {
      const calls = api([JIRA], { "GET /folders": () => ({ json: { items: [FOLDER] } }), "PATCH /credentials/c1/meta": () => ({ json: JIRA }) });
      renderApp(<App />, { route: "/config/credentials" });
      const tile = (await screen.findByRole("link", { name: /^Jira produkcja/ })).closest("li") as HTMLElement;
      const folderTile = screen.getByRole("link", { name: /^Produkcja/ }).closest("li") as HTMLElement;
      const data = dt();
      fireEvent.dragStart(tile, { dataTransfer: data });
      fireEvent.dragOver(folderTile, { dataTransfer: data });
      fireEvent.drop(folderTile, { dataTransfer: data });
      await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/credentials/c1/meta")?.body).toEqual({ folder_id: "f1" }));
      expect(calls.some((c) => c.method === "GET" && c.path.startsWith("/folders") && c.path.includes("scope=credentials"))).toBe(true);
    });

    it("folder ma własne strony, a „Wyżej” jest też na drugiej stronie", async () => {
      const many = Array.from({ length: 30 }, (_, i) => ({ ...JIRA, id: `m${i}`, name: `Klucz ${String(i).padStart(2, "0")}`, folder_id: "f1" }));
      api(many, { "GET /folders": () => ({ json: { items: [FOLDER] } }) });
      const user = userEvent.setup();
      renderApp(<App />, { route: "/config/credentials?folder=f1" });
      await screen.findAllByRole("link", { name: /Klucz 00/ });
      expect(screen.getByRole("link", { name: /Wyżej/ })).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: /Klucz 29/ })).not.toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Następna strona" }));
      expect((await screen.findAllByRole("link", { name: /Klucz 29/ })).length).toBeGreaterThan(0);
      expect(screen.queryByRole("link", { name: /Klucz 00/ })).not.toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Wyżej/ })).toBeInTheDocument();
    });

    it("nowe poświadczenie z widoku folderu ląduje w tym folderze", async () => {
      const calls = api([], {
        "GET /folders": () => ({ json: { items: [FOLDER] } }),
        "POST /credentials": () => ({ status: 201, json: { ...JIRA, id: "c2" } }),
        "PATCH /credentials/c2/meta": () => ({ json: JIRA }),
      });
      const user = userEvent.setup();
      renderApp(<App />, { route: "/config/credentials?folder=f1" });
      await user.click(await screen.findByRole("link", { name: "Dodaj poświadczenie" }));
      await user.type(screen.getByLabelText(/Nazwa/), "Nowe");
      await user.type(screen.getByLabelText(/Klucz \*/), "sekret");
      await saveForm(user);
      await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/credentials/c2/meta")?.body).toEqual({ folder_id: "f1" }));
    });
  });

  it("odłączenie konta logowania odbiera token, a przycisk znika do ponownego zalogowania", async () => {
    const cred = { id: "c9", name: "CRM", kind: "oauth2_browser", meta: { token_url: "https://l.example/token" }, has_secret: true, connected: true, created_at: "2026-12-19T10:00:00Z", rotated_at: null, used_by: [] };
    const calls = api([cred], {
      "GET /credentials/c9": () => ({ json: cred }),
      "POST /credentials/c9/oauth/disconnect": () => ({ json: { ...cred, connected: false } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/credentials/c9" });
    await user.click(await screen.findByRole("button", { name: "Odłącz konto" }));
    expect(await screen.findByText(/Konto odłączone/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/credentials/c9/oauth/disconnect")).toBe(true);
    expect(screen.queryByRole("button", { name: "Odłącz konto" })).toBeNull();
    expect(screen.getByRole("button", { name: "Zaloguj ponownie" })).toBeInTheDocument();
  });
});

describe("podpis SigV4", () => {
  it("dzieli pola na sekret i ustawienia, pusty token sesji pomija", () => {
    const values = { access_key_id: "AK", secret_access_key: "SK", session_token: "", region: " eu-test-1 ", service: "demo" };
    expect(toPayload({ name: "Podpis", kind: "sigv4", values })).toEqual({
      secret: { access_key_id: "AK", secret_access_key: "SK" },
      meta: { region: "eu-test-1", service: "demo" },
    });
  });
});
