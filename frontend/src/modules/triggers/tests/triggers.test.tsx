// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { resetAddons } from "@/modules/addons";
import { setAddonImporter, type TriggerFormProps } from "@/modules/addons/sdk";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";

const HOOK = { id: "t1", name: "Jira", kind: "webhook", event_name: "nowe_zgloszenie", enabled: true, config: {}, last_error: null };
const KAFKA = { id: "t2", name: "Kafka", kind: "kafka", event_name: "z_kafki", enabled: true, config: { bootstrap_servers: "k:9092", topic: "t", group_id: "g" }, last_error: "Brak połączenia" };

describe("Usługi wyzwalające", () => {
  it("lista pokazuje źródła z rodzajem, zdarzeniem i błędem połączenia", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /trigger-services": () => ({ json: { items: [HOOK, KAFKA] } }) });
    renderApp(<App />, { route: "/config/triggers" });
    expect(await screen.findByRole("link", { name: /^Jira/ })).toHaveTextContent("Zdarzenie: nowe_zgloszenie");
    expect(screen.getByRole("link", { name: /^Kafka/ })).toHaveTextContent("Błąd połączenia");
  });

  it("usługa z dodatku prowadzi do źródła, a nowa usługa podpowiada dodatek", async () => {
    const DEVICE = { id: "t9", name: "Mysz", kind: "addon", event_name: "klik", enabled: true, last_error: null, listener: { state: "connected", since: null, error: null }, config: { addon: "udm", label: "MX Master", path: "abc", source: {}, sample: { kind: "json", json: { button: "left" } } } };
    const mocks = {
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [{ id: "udm", name: "UDM", version: "1", description: {}, web: "/x.js", triggers: { pl: "Urządzenie", en: "Device" } }], available: [] } }),
      "GET /trigger-services/t9": () => ({ json: DEVICE }),
      "GET /trigger-services": () => ({ json: { items: [DEVICE] } }),
    };
    resetAddons();
    mockApi(mocks);
    const first = renderApp(<App />, { route: "/config/triggers/t9" });
    expect(await screen.findByRole("link", { name: "MX Master" })).toHaveAttribute("href", expect.stringContaining("/udm/abc"));
    for (const title of ["Podstawowe informacje", "Konfiguracja"]) expect(screen.getByRole("region", { name: title })).toBeInTheDocument();
    first.unmount();
    const second = renderApp(<App />, { route: "/config/triggers/t9/test" });
    await waitFor(() => expect((screen.getByRole("textbox", { name: /Treść|JSON/ }) as HTMLTextAreaElement).value).toContain("left"));
    second.unmount();
    resetAddons();
  });

  it("usługi dodatków mają w filtrze i na liście nazwę swojego dodatku", async () => {
    const addon = (id: string, name: string, pl: string) => ({ id, name, version: "1", description: {}, web: "/x.js", triggers: { pl, en: pl } });
    const service = (id: string, name: string, from: string) => ({ id, name, kind: "addon", event_name: "e", enabled: true, last_error: null, config: { addon: from } });
    resetAddons();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [addon("udm", "UDM", "Urządzenie"), addon("talker", "Talker", "Rozmowa")], available: [] } }),
      "GET /trigger-services": () => ({ json: { items: [service("a", "Umówiona wizyta", "talker"), service("b", "Po usuniętym", "brak")], kinds: ["addon:brak", "addon:talker", "addon:udm"] } }),
    });
    renderApp(<App />, { route: "/config/triggers" });
    const tile = await screen.findByRole("link", { name: /^Umówiona wizyta/ });
    await waitFor(() => expect(tile).toHaveTextContent("Rozmowa"));
    expect(screen.getByRole("link", { name: /^Po usuniętym/ })).toHaveTextContent("Dodatek");
    await userEvent.setup().click(screen.getByRole("button", { name: /Filtr/ }));
    for (const label of ["Rozmowa", "Urządzenie", "Dodatek"]) expect(await screen.findByRole("button", { name: label })).toBeInTheDocument();
    resetAddons();
  });

  it("nowa usługa z dodatku: rodzaj obok pozostałych, formularz dodatku i zapis jego trasą", async () => {
    function TriggerForm({ onChange }: TriggerFormProps) {
      return <button type="button" onClick={() => onChange({ url: "/x/udm/trigger-services", body: { device_id: "abc" }, suggested: { name: "Inna", event_name: "klik" } })}>Wybierz mysz</button>;
    }
    setAddonImporter(() => Promise.resolve({ TriggerForm }));
    resetAddons();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [{ id: "udm", name: "UDM", version: "1", description: {}, web: "/x.js", triggers: { pl: "Urządzenie", en: "Device" } }], available: [] } }),
      "POST /x/udm/trigger-services": () => ({ json: { id: "t9" } }),
      "POST /trigger-services/t9/stop": () => ({ json: {} }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.click(await screen.findByRole("radio", { name: "Urządzenie (UDM)" }));
    expect(screen.queryByText("Autoryzacja")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Nazwa/), "Klik");
    await saveForm(user);
    expect(await screen.findByText("Wybierz urządzenie i to, na co nasłuchiwać.")).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: /Uruchom|po zapisie/ }));
    await user.click(await screen.findByRole("button", { name: "Wybierz mysz" }));
    await saveForm(user);
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("/trigger-services/t9/stop"))).toBe(true));
    expect(calls.find((c) => c.path.endsWith("/x/udm/trigger-services"))?.body).toEqual({ device_id: "abc", name: "Klik", event_name: "klik" });
    resetAddons();
  });

  it("wejście na listę prosi słuchaczy o ponowne połączenie", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services": () => ({ json: { items: [KAFKA] } }),
      "POST /trigger-services/reconnect": () => ({ json: { woken: 1 } }),
    });
    renderApp(<App />, { route: "/config/triggers" });
    await screen.findByRole("link", { name: /^Kafka/ });
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/trigger-services/reconnect"))).toBe(true));
  });

  it("nowy webhook: po zapisie osobny ekran z adresem widocznym tylko raz", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /trigger-services": () => ({ status: 201, json: { ...HOOK, token: "SEKRET", hook_path: "/api/hooks/SEKRET" } }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Jira");
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "nowe_zgloszenie");
    await saveForm(user);
    const url = await screen.findByLabelText("Adres webhooka");
    expect(url).toHaveValue(`${window.location.origin}/api/hooks/SEKRET`);
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Jira", kind: "webhook", event_name: "nowe_zgloszenie", enabled: true, config: {} });
  });

  it("usługa dostępna z zewnątrz zapisuje flagę i pokazuje adres mostu obok wewnętrznego", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
      "GET /trigger-services/bridge": () => ({ json: { enabled: true, public_url: "https://hooks.firma.pl" } }),
      "POST /trigger-services": () => ({ status: 201, json: { ...HOOK, hook_path: "/api/hooks/X", public_base: "https://hooks.firma.pl" } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/Nazwa/), "Jira");
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "nowe_zgloszenie");
    await user.click(screen.getByRole("switch", { name: "Dostępna z zewnątrz (przez most)" }));
    await saveForm(user);
    expect(await screen.findByLabelText("Adres z zewnątrz")).toHaveValue("https://hooks.firma.pl/api/hooks/X");
    expect(screen.getByLabelText("Adres webhooka")).toHaveValue(`${window.location.origin}/api/hooks/X`);
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ config: { external: true } });
  });

  it("nowy adres: ikona pyta o potwierdzenie i dopiero wtedy generuje", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: HOOK }),
      "GET /trigger-services/t1/token": () => ({ json: { hook_path: "/api/hooks/STARY" } }),
      "POST /trigger-services/t1/token": () => ({ json: { hook_path: "/api/hooks/NOWY" } }),
    });
    renderApp(<App />, { route: "/config/triggers/t1" });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Wygeneruj nowy adres" }));
    expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/token"))).toBe(false);
    await user.click(screen.getByRole("button", { name: "Wygeneruj" }));
    expect(await screen.findByDisplayValue(`${window.location.origin}/api/hooks/NOWY`)).toBeInTheDocument();
  });

  it("bez włączonego bridge opcji „z zewnątrz” nie ma", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/bridge": () => ({ json: { enabled: false, public_url: null } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    expect(await screen.findByRole("switch", { name: "Włączona" })).toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Dostępna z zewnątrz (przez most)" })).not.toBeInTheDocument();
  });

  it("widok prosty ukrywa ustawienia dostawcy, a zapis ich nie gubi", async () => {
    const user = userEvent.setup();
    const config = { split: "entry.changes", response_status: 200 };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: { ...HOOK, config } }),
      "PUT /trigger-services/t1": () => ({ json: HOOK }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/t1" });
    await waitFor(() => expect(screen.getByLabelText(/Nazwa/)).toHaveValue("Jira"));
    expect(screen.queryByText("Ustawienia dostawcy zdarzeń")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Nazwa/), " 2");
    await saveForm(user);
    await waitFor(() => expect((calls.find((c) => c.method === "PUT")?.body as { config: unknown } | undefined)?.config).toEqual(config));
  });

  it("Rekord zewnętrzny: obiekt, stan odpytywania i odstęp, bez usuwania", async () => {
    const user = userEvent.setup();
    const RECORD = { id: "t7", name: "Rekord: Zamówienia", kind: "record", event_name: "rekord: Zamówienia", enabled: true, object_id: "o1", last_error: null, config: { field: "placed", interval_minutes: 5 }, record: { object_id: "o1", object_name: "Zamówienia", field: "placed", mark: "2026-03-03T10:30", last_at: null, next_at: null } };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t7": () => ({ json: RECORD }),
      "PUT /trigger-services/t7": () => ({ json: RECORD }),
      "GET /trigger-services": () => ({ json: { items: [RECORD] } }),
    });
    const list = renderApp(<App />, { route: "/config/triggers" });
    const tile = await screen.findByRole("link", { name: /^Rekord: Zamówienia/ });
    expect(tile).toHaveTextContent("Zamówienia · zdarzenie: rekord: Zamówienia");
    expect(screen.queryByRole("button", { name: "Usuń: Rekord: Zamówienia" })).not.toBeInTheDocument();
    list.unmount();
    renderApp(<App />, { route: "/config/triggers/t7" });
    expect(await screen.findByRole("link", { name: "Zamówienia" })).toHaveAttribute("href", "/config/objects/o1");
    expect(screen.getByText("2026-03-03T10:30")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Usuń" })).not.toBeInTheDocument();
    const interval = screen.getByRole("spinbutton", { name: /Odpytuj co/ });
    await user.clear(interval);
    await user.type(interval, "15");
    await saveForm(user);
    await waitFor(() => expect((calls.find((c) => c.method === "PUT")?.body as { config: unknown } | undefined)?.config).toEqual({ interval_minutes: 15 }));
  });

  it("zapisane potwierdzenie adresu i podpis wracają w edycji z zaznaczonymi checkboxami", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const saved = {
      ...HOOK,
      config: {
        verify: { challenge_param: "hub.challenge", token_param: "hub.verify_token", token: "moje" },
        signature: { header: "X-Hub-Signature-256", prefix: "sha256=", algorithm: "sha256", encoding: "hex", credential_id: "c1" },
      },
    };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: saved }),
      "GET /trigger-services/t1/token": () => ({ json: { hook_path: "/api/hooks/X" } }),
    });
    renderApp(<App />, { route: "/config/triggers/t1" });
    expect(await screen.findByRole("checkbox", { name: "Potwierdzenie adresu (GET)" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Podpis HMAC" })).toBeChecked();
    expect(screen.getByLabelText(/Oczekiwana wartość/)).toHaveValue("moje");
  });

  it("webhook z ustawieniami dostawcy zapisuje tylko włączone opcje", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /trigger-services": () => ({ status: 201, json: { ...HOOK, hook_path: "/api/hooks/X" } }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Leady");
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "lead");
    await user.click(screen.getByText("Ustawienia dostawcy zdarzeń"));
    expect(screen.queryByLabelText("Parametr do odesłania")).toBeNull();
    expect(screen.queryByLabelText("Nagłówek z podpisem")).toBeNull();
    await user.click(screen.getByRole("checkbox", { name: "Potwierdzenie adresu (GET)" }));
    await user.type(screen.getByLabelText("Parametr do odesłania"), "hub.challenge");
    await user.type(screen.getByLabelText("Parametr do sprawdzenia"), "hub.verify_token");
    await user.type(screen.getByLabelText(/Oczekiwana wartość/), "moje");
    await user.click(screen.getByRole("radio", { name: "200" }));
    await user.type(screen.getByLabelText("Osobne zdarzenie dla elementu listy"), "entry.changes");
    await saveForm(user);
    await waitFor(() =>
      expect((calls.find((c) => c.method === "POST" && c.path.endsWith("/trigger-services"))?.body as { config: unknown }).config).toEqual({
        verify: { challenge_param: "hub.challenge", token_param: "hub.verify_token", token: "moje" },
        response_status: 200,
        split: "entry.changes",
      }),
    );
  });

  it("Temat wymaga serwerów, tematu i grupy; ekran adresu bez tokena nie pokazuje sekretu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /trigger-services": () => ({ status: 201, json: { ...KAFKA, hook_path: null } }),
      "GET /trigger-services": () => ({ json: { items: [KAFKA] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Kafka");
    await user.click(screen.getByRole("radio", { name: "Temat" }));
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "z_kafki");
    await user.type(screen.getByLabelText(/Serwery/), "k:9092");
    await user.type(screen.getByLabelText(/Temat/), "t");
    await user.type(screen.getByLabelText(/Grupa konsumentów/), "g");
    await saveForm(user);
    await waitFor(() => expect((calls.find((c) => c.method === "POST")?.body as { config: unknown }).config).toEqual({ bootstrap_servers: "k:9092", topic: "t", group_id: "g", tls: false }));
  });

  it("webhook z OAuth: sprawdza IdP i zapisuje konfigurację autoryzacji", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /trigger-services/check-auth": () => ({ json: { keys: 2 } }),
      "POST /trigger-services": () => ({ status: 201, json: { ...HOOK, hook_path: "/api/hooks/X" } }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Czat");
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "czat");
    await user.click(screen.getByRole("radio", { name: "OAuth (zewnętrzny IdP)" }));
    await user.type(screen.getByLabelText(/Wystawca tokenów/), "https://idp.pl");
    await user.type(screen.getByLabelText(/Odbiorca tokenów/), "abpm");
    await user.type(screen.getByLabelText(/Wymagane scope/), "a:b c:d");
    await user.click(screen.getByRole("button", { name: "Sprawdź IdP" }));
    expect(await screen.findByText(/liczba kluczy: 2/)).toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path.endsWith("/trigger-services"))?.body).toMatchObject({ config: { auth: { mode: "oauth_external", issuer: "https://idp.pl", audience: "abpm", scopes: ["a:b", "c:d"] } } }));
  });

  it("webhook z serwerem OAuth XBPM: dodanie klienta pokazuje sekret raz", async () => {
    const user = userEvent.setup();
    let items: unknown[] = [];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: { ...HOOK, config: { auth: { mode: "oauth_internal" } } } }),
      "GET /trigger-services/t1/token": () => ({ json: { hook_path: "/api/hooks/X" } }),
      "GET /trigger-services/t1/clients": () => ({ json: { items } }),
      "POST /trigger-services/t1/clients": () => {
        items = [{ id: "c1", name: "Czat", client_id: "abpm_1", last_used_at: null }];
        return { status: 201, json: { id: "c1", name: "Czat", client_id: "abpm_1", client_secret: "TAJNE" } };
      },
    });
    renderApp(<App />, { route: "/config/triggers/t1" });
    await user.type(await screen.findByLabelText("Nazwa nowego klienta"), "Czat");
    await user.click(screen.getByRole("button", { name: "Dodaj klienta" }));
    expect(await screen.findByText(/client_secret: TAJNE/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Usuń klienta Czat" })).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Czat" });
  });

  it("Temat z TLS i poświadczeniem: login i hasło dają wybór mechanizmu SASL, klucz API nie jest na liście", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /credentials": () => ({ json: { items: [{ id: "c1", name: "Kafka prod", kind: "basic" }, { id: "c2", name: "Klucz", kind: "api_key" }, { id: "c3", name: "IdP", kind: "oauth2_client_credentials" }] } }),
      "POST /trigger-services": () => ({ status: 201, json: { ...KAFKA, hook_path: null } }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Kafka");
    await user.click(screen.getByRole("radio", { name: "Temat" }));
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "z_kafki");
    await user.type(screen.getByLabelText(/Serwery/), "k:9093");
    await user.type(screen.getByLabelText(/Temat/), "t");
    await user.type(screen.getByLabelText(/Grupa konsumentów/), "g");
    // wybór w oknie z szukaniem i stronami, serwer oddaje tylko rodzaje dla brokera
    const choose = async (name: RegExp) => {
      await user.click(screen.getByRole("button", { name: "Wybierz: Poświadczenie" }));
      await user.click(await screen.findByRole("radio", { name }));
    };
    await choose(/IdP/);
    expect(calls.some((c) => c.path.startsWith("/credentials?kind=basic%2Cbearer") || c.path.startsWith("/credentials?kind=basic,bearer"))).toBe(true);
    expect(screen.queryByRole("radio", { name: "SCRAM-SHA-256" })).not.toBeInTheDocument();
    await choose(/Kafka prod/);
    await user.click(screen.getByRole("radio", { name: "SCRAM-SHA-256" }));
    await user.click(screen.getByRole("switch", { name: "Szyfrowanie TLS" }));
    await saveForm(user);
    await waitFor(() => expect((calls.find((c) => c.method === "POST")?.body as { config: unknown }).config).toEqual({ bootstrap_servers: "k:9093", topic: "t", group_id: "g", tls: true, sasl_mechanism: "SCRAM-SHA-256", credential_id: "c1" }));
  });

  it("wejście na ekran adresu bez tokena (odświeżenie) pokazuje komunikat, nie adres", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    renderApp(<App />, { route: "/config/triggers/t1/hook" });
    expect(await screen.findByText(/Adresu nie da się już pokazać/)).toBeInTheDocument();
  });

  it("dziennik zdarzeń: status, próby i link do przebiegu", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1/events": () => ({ json: { items: [{ id: "e1", status: "done", attempts: 1, error: null, runs: ["r1"], payload: { klient: "ACME" }, received_at: "2026-11-24T10:00:00Z" }, { id: "e2", status: "failed", attempts: 5, error: "Proces: brak parametru", runs: [], payload: {}, received_at: "2026-11-24T09:00:00Z" }] } }),
    });
    renderApp(<App />, { route: "/config/triggers/t1/events" });
    expect(await screen.findByText("przetworzone")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "przebieg" })).toHaveAttribute("href", "/runs/r1");
    expect(screen.getByText("Proces: brak parametru")).toBeInTheDocument();
  });

  it("dziennik: zdarzenie bez odbiorcy i odrzucone zostają z powodem, nieudane da się przetworzyć ponownie", async () => {
    const user = userEvent.setup();
    const events = [
      { id: "e1", status: "unmatched", attempts: 1, error: "Żaden opublikowany proces nie czeka na zdarzenie „NewOrder”.", source: "orders:0:15", runs: [], payload: { id: "1" }, received_at: "2026-12-01T15:22:00Z" },
      { id: "e2", status: "rejected", attempts: 0, error: "Treść wiadomości nie jest poprawnym JSON.", runs: [], payload: { value: "x" }, received_at: "2026-12-01T15:21:00Z" },
      { id: "e3", status: "done", attempts: 1, error: null, runs: ["r1"], started: [{ process_id: "p1", process: "Order", run_id: "r1" }], payload: {}, received_at: "2026-12-01T15:20:00Z" },
    ];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: { ...HOOK, events: { counts: { done: 1, unmatched: 1, rejected: 1 }, last_at: "2026-12-01T15:22:00Z" } } }),
      "GET /trigger-services/t1/events": () => ({ json: { items: events, total: 3 } }),
      "POST /trigger-services/t1/events/e1/replay": () => ({ status: 202, json: { id: "e1", status: "done", error: null } }),
    });
    renderApp(<App />, { route: "/config/triggers/t1/events" });
    expect(await screen.findByText("bez odbiorcy")).toBeInTheDocument();
    expect(screen.getByText(/nie czeka na zdarzenie/)).toBeInTheDocument();
    expect(screen.getByText("orders:0:15")).toBeInTheDocument();
    expect(screen.getByText("odrzucone")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "przebieg: Order" })).toHaveAttribute("href", "/runs/r1");
    expect(screen.getByText("3 z 3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przetwórz ponownie" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/trigger-services/t1/events/e1/replay")).toBe(true));
    await user.click(screen.getByRole("radio", { name: "Nieudane" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("/events?") && c.path.includes("status=failed"))).toBe(true));
  });

  it("formularz usługi pokazuje ostatnią wiadomość i liczniki z 24 h z przejściem do dziennika", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: { ...HOOK, processes: [], events: { counts: { done: 2, failed: 1 }, last_at: "2026-12-01T15:22:00Z" } } }),
    });
    renderApp(<App />, { route: "/config/triggers/t1" });
    const panel = await screen.findByRole("link", { name: /Dziennik zdarzeń/ });
    expect(panel).toHaveAttribute("href", "/config/triggers/t1/events");
    expect(panel).toHaveTextContent("przetworzone: 2");
    expect(panel).toHaveTextContent("nieudane: 1");
  });
});

describe("Testowe zdarzenie", () => {
  it("wysyła próbkę z edytowalnym body i pokazuje link do przebiegu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: HOOK }),
      "POST /trigger-services/t1/test-event": () => ({ status: 202, json: { event_id: "e1", duplicate: false } }),
      "GET /trigger-services/t1/events": () => ({ json: { items: [{ id: "e1", status: "done", attempts: 1, error: null, runs: ["r9"], payload: {}, received_at: "2026-11-25T10:00:00Z" }] } }),
    });
    renderApp(<App />, { route: "/config/triggers/t1/test" });
    const body = await screen.findByLabelText("Treść zdarzenia (JSON)");
    expect((body as HTMLTextAreaElement).value).toBe("");
    await user.click(body);
    await user.paste('{"customer": {"company": {"companyNumber": "00000001"}}}');
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    expect(await screen.findByRole("link", { name: "przebieg" })).toHaveAttribute("href", "/runs/r9");
    const post = calls.find((c) => c.method === "POST");
    expect((post?.body as { payload: { customer: { company: { companyNumber: string } } } }).payload.customer.company.companyNumber).toBe("00000001");
  });

  it("niepoprawny JSON nie jest wysyłany", async () => {
    const user = userEvent.setup();
    const calls = mockApi({ "GET /me": () => ({ json: ADMIN }) });
    renderApp(<App />, { route: "/config/triggers/t1/test" });
    const body = await screen.findByLabelText("Treść zdarzenia (JSON)");
    await user.clear(body);
    await user.type(body, "nie json");
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    expect(await screen.findByText("Treść musi być poprawnym obiektem JSON.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
});

describe("Przykładowe żądanie zdarzenia", () => {
  it("treść JSON i lista plików zapisują się jako przykład, drzewo pokazuje pola i pliki", async () => {
    let saved: unknown = null;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/t1": () => ({ json: HOOK }),
      "GET /credentials?limit=100": () => ({ json: { items: [] } }),
      "PUT /trigger-services/t1/sample": (body) => {
        saved = (body as { sample: unknown }).sample;
        return { json: { ...HOOK, config: { sample: saved } } };
      },
      "POST /trigger-services/t1/sample/from-last": () => ({ json: { ...HOOK, config: { sample: { kind: "json", json: { numer: "Z7" } } } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/triggers/t1" });
    const card = await screen.findByRole("region", { name: "Przykładowe żądanie" });
    const area = within(card).getByLabelText("Treść żądania (JSON)");
    await user.click(area);
    await user.paste("nie json");
    expect(within(card).getByText("To nie jest poprawny JSON.")).toBeInTheDocument();
    await saveForm(user);
    expect(saved).toBeNull();
    await user.click(area);
    await user.clear(area);
    await user.paste('{"zamowienie": {"numer": "Z1"}}');
    await saveForm(user);
    await waitFor(() => expect(saved).toEqual({ kind: "json", json: { zamowienie: { numer: "Z1" } } }));
    expect(within(card).getByRole("list", { name: "Pola, które dostanie proces" })).toHaveTextContent("zamowienie");
    // lista plików: nazwa, typ i rozmiar z wybranych plików
    await user.click(within(card).getByRole("radio", { name: "Lista plików" }));
    const input = within(card).getByLabelText("Dodaj pliki");
    await user.upload(input, [new File(["a"], "a.pdf", { type: "application/pdf" }), new File(["bb"], "b.png", { type: "image/png" })]);
    await waitFor(() => expect(saved).toEqual({ kind: "files", files: [{ name: "a.pdf", content_type: "application/pdf", size: 1 }, { name: "b.png", content_type: "image/png", size: 2 }] }));
    expect(within(card).getByRole("list", { name: "Pola, które dostanie proces" })).toHaveTextContent("plik: a.pdf");
    await user.click(within(card).getByRole("button", { name: "Zapamiętaj ostatnie żądanie" }));
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("/sample/from-last"))).toBe(true));
    expect(await within(card).findByLabelText("Treść żądania (JSON)")).toHaveValue(JSON.stringify({ numer: "Z7" }, null, 2));
  });
});

describe("Wyzwalacz kolejki", () => {
  it("adres, kolejka, poświadczenie i powiązanie, zapis konfiguracji", async () => {
    const user = userEvent.setup();
    const RABBIT = { id: "t3", name: "Rabbit", kind: "rabbitmq", event_name: "z_kolejki", enabled: true, config: {}, last_error: null };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /credentials": () => ({ json: { items: [{ id: "c1", name: "Rabbit login", kind: "basic" }], total: 1 } }),
      "POST /trigger-services": () => ({ status: 201, json: { ...RABBIT, hook_path: null } }),
      "GET /trigger-services": () => ({ json: { items: [RABBIT] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Rabbit");
    await user.click(screen.getByRole("radio", { name: "Kolejka" }));
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "z_kolejki");
    await user.type(screen.getByLabelText(/Adres/), "amqps://rabbit:5671/abpm");
    await user.type(screen.getByLabelText(/^Kolejka/), "zamowienia");
    await user.click(screen.getByRole("button", { name: "Wybierz: Poświadczenie" }));
    await user.click(await screen.findByRole("radio", { name: /Rabbit login/ }));
    await user.type(screen.getByLabelText("Exchange"), "abpm");
    await user.type(screen.getByLabelText("Routing key"), "nowe");
    expect(screen.getByRole("switch", { name: "Uruchom po zapisie" })).toBeChecked();
    await saveForm(user);
    const config = { url: "amqps://rabbit:5671/abpm", queue: "zamowienia", exchange: "abpm", routing_key: "nowe", prefetch: 10, credential_id: "c1" };
    await waitFor(() => expect((calls.find((c) => c.method === "POST" && c.path === "/trigger-services")?.body as { config: unknown }).config).toEqual(config));
  });

  it("stan słuchacza z kropką i przycisk Stop zatrzymuje go", async () => {
    const user = userEvent.setup();
    const listener = { state: "connected", since: "2026-11-30T10:00:00+00:00", error: null };
    const RABBIT = { id: "t3", name: "Rabbit", kind: "rabbitmq", event_name: "z_kolejki", enabled: true, config: { url: "amqp://r", queue: "q" }, last_error: null, listener, created_at: "2026-11-30T09:00:00+00:00" };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /credentials?limit=100": () => ({ json: { items: [] } }),
      "GET /trigger-services/t3": () => ({ json: { ...RABBIT, processes: [] } }),
      "POST /trigger-services/t3/stop": () => ({ json: { ...RABBIT, enabled: false, listener: { state: "stopped", since: null, error: null } } }),
    });
    renderApp(<App />, { route: "/config/triggers/t3" });
    const panel = await screen.findByRole("region", { name: "Stan" });
    expect(await within(panel).findByRole("status")).toHaveTextContent("Połączony");
    expect(screen.queryByRole("switch", { name: "Włączona" })).not.toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(within(panel).getByRole("status")).toHaveTextContent("Zatrzymany"));
    expect(calls.some((c) => c.path === "/trigger-services/t3/stop")).toBe(true);
    expect(within(panel).getByRole("button", { name: "Start" })).toBeInTheDocument();
  });
});

describe("Odbiornik SOAP", () => {
  it("nowy odbiornik SOAP: po zapisie ekran z adresem SOAP i opisem koperty", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /trigger-services": () => ({ status: 201, json: { ...HOOK, kind: "soap", token: "S", hook_path: "/api/soap/S" } }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Wnioski SOAP");
    await user.click(screen.getByRole("radio", { name: /SOAP/ }));
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "zgloszenie");
    await saveForm(user);
    expect(await screen.findByLabelText("Adres odbiornika SOAP")).toHaveValue(`${window.location.origin}/api/soap/S`);
    expect(screen.getByText(/kopertę SOAP 1.1 albo 1.2/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ kind: "soap", event_name: "zgloszenie", config: {} });
  });
});

const INPUTS = { sections: [{ title: "", columns: 1, fields: [{ key: "klient", label: "Klient", type: "text", required: true, help: "", options: [] }] }] };
const PROC = { id: "p1", name: "Raport", description: "", ready: true, published_version: 1, trigger_kind: "manual", spec: { name: "Raport", trigger: { kind: "manual", event: "" }, inputs: INPUTS } };
const inMinutes = (m: number) => new Date(Date.now() + m * 60000).toISOString();
const SCHED = {
  id: "s1",
  name: "Raport co rano",
  kind: "schedule",
  event_name: "raport_rano",
  enabled: true,
  config: { cron: "0 8 * * 1-5" },
  last_error: null,
  schedule: { next_at: inMinutes(90), prev_at: inMinutes(-30), last_at: inMinutes(-30) },
};

describe("Harmonogram", () => {
  it("kafelek pokazuje zdarzenie, cron i odliczanie do następnego uruchomienia", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /trigger-services": () => ({ json: { items: [SCHED] } }) });
    renderApp(<App />, { route: "/config/triggers" });
    const tile = await screen.findByRole("link", { name: /^Raport co rano/ });
    expect(tile).toHaveTextContent("raport_rano · 0 8 * * 1-5");
    expect(tile).toHaveTextContent(/za 1 h (29|30) min/);
  });

  it("nowy harmonogram: nazwa zdarzenia i wzór cron, bez wskazywania procesów", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/cron-preview": () => ({ json: { timezone: "Europe/Warsaw", runs: ["2026-12-02T07:00:00Z", "2026-12-03T07:00:00Z", "2026-12-04T07:00:00Z"] } }),
      "POST /trigger-services": () => ({ status: 201, json: { ...SCHED, hook_path: null } }),
      "GET /trigger-services": () => ({ json: { items: [SCHED] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new?kind=schedule" });
    await user.type(await screen.findByLabelText(/Nazwa/, { selector: "input" }), "Raport co rano");
    await user.type(screen.getByRole("textbox", { name: /^Zdarzenie/ }), "raport_rano");
    await user.click(screen.getByRole("button", { name: "Poniedziałki 8:00" }));
    expect(screen.getByLabelText(/Harmonogram \(cron\)/)).toHaveValue("0 8 * * 1");
    expect(await screen.findByText(/Najbliższe terminy \(Europe\/Warsaw\)/)).toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Raport co rano", kind: "schedule", event_name: "raport_rano", enabled: true, config: { cron: "0 8 * * 1" } }));
  });

  it("ekran harmonogramu: duże odliczanie, Uruchom teraz z linkiem do przebiegu, dziennik uruchomień", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes": () => ({ json: { items: [PROC] } }),
      "GET /processes/p1": () => ({ json: PROC }),
      "GET /trigger-services/cron-preview": () => ({ json: { timezone: "Europe/Warsaw", runs: [] } }),
      "GET /trigger-services/s1": () => ({ json: { ...SCHED, processes: [{ id: "p1", name: "Raport", inactive: "unpublished" }], events: { counts: { done: 3 }, last_at: SCHED.schedule.last_at } } }),
      "POST /trigger-services/s1/run-now": () => ({ status: 202, json: { event_id: "e9", status: "done", error: null, runs: ["r9"] } }),
    });
    renderApp(<App />, { route: "/config/triggers/s1" });
    expect(await screen.findByRole("timer")).toHaveTextContent(/1 h (29|30) min/);
    for (const link of await screen.findAllByRole("link", { name: /Dziennik uruchomień/ })) expect(link).toHaveAttribute("href", "/config/triggers/s1/events");
    expect(await screen.findByRole("table", { name: "Procesy ze zdarzeniem" })).toHaveTextContent("Nie uruchomi się: proces nie jest opublikowany");
    await user.click(screen.getByRole("button", { name: "Uruchom teraz" }));
    expect(await screen.findByRole("link", { name: "przebieg" })).toHaveAttribute("href", "/runs/r9");
    expect(calls.some((c) => c.method === "POST" && c.path === "/trigger-services/s1/run-now")).toBe(true);
  });

  it("dziennik uruchomień: termin z cronu, uruchomienie ręczne i ładunek", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/s1": () => ({ json: SCHED }),
      "GET /trigger-services/s1/events": () => ({
        json: {
          total: 2,
          items: [
            { id: "e2", status: "done", attempts: 1, error: null, source: "now:abc", runs: ["r2"], started: [{ process_id: "p1", process: "Raport", run_id: "r2" }], payload: { harmonogram: "Raport co rano" }, received_at: "2026-12-01T10:00:00Z" },
            { id: "e1", status: "unmatched", attempts: 1, error: "Proces harmonogramu nie istnieje albo nie jest opublikowany.", source: "schedule:2026-12-01T07:00:00+00:00", runs: [], payload: {}, received_at: "2026-12-01T07:00:05Z" },
          ],
        },
      }),
    });
    renderApp(<App />, { route: "/config/triggers/s1/events" });
    expect(await screen.findByRole("heading", { name: "Dziennik uruchomień" })).toBeInTheDocument();
    expect(await screen.findByText("uruchomione ręcznie")).toBeInTheDocument();
    expect(screen.getByText(/^termin /)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /harmonogram/ }));
    expect(screen.getByText(/"harmonogram": "Raport co rano"/)).toBeInTheDocument();
  });
});

describe("Formularz", () => {
  it("sekcja „Proces do uruchomienia” z odnośnikiem i stanem; wszystkie sekcje zwijane, bez listy procesów ze zdarzeniem", async () => {
    const user = userEvent.setup();
    const form = { id: "f1", name: "Zgłoszenie", kind: "form", event_name: "formularz: Zgłoszenie", enabled: true, last_error: null, config: { channels: "form", process_id: "p1", mapping: {}, form: INPUTS } };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes": () => ({ json: { items: [PROC] } }),
      "GET /processes/p1": () => ({ json: PROC }),
      "GET /trigger-services/f1": () => ({ json: { ...form, processes: [{ id: "p1", name: "Raport", inactive: "unpublished" }] } }),
      "GET /trigger-services/f1/token": () => ({ json: { hook_path: "/public/form/T", channels: "form" } }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    const section = await screen.findByRole("region", { name: "Proces do uruchomienia" });
    expect(await within(section).findByRole("link", { name: "Otwórz proces" })).toHaveAttribute("href", "/processes/p1");
    expect(screen.getByText("Nie uruchomi się: proces nie jest opublikowany")).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Procesy ze zdarzeniem" })).not.toBeInTheDocument();
    expect(within(section).getByRole("region", { name: "Parametry procesu" })).toBeInTheDocument();
    for (const title of ["Parametry procesu", "Proces do uruchomienia", "Podstawowe informacje", "Konfiguracja"]) {
      const toggle = screen.getByRole("button", { name: `Zwiń: ${title}` });
      await user.click(toggle);
      expect(toggle).toHaveAttribute("aria-expanded", "false");
      await user.click(toggle); // stan zwinięcia pamięta ciasteczko, więc wraca dla następnych testów
    }
  });
});

describe("Kontrakt odbiornika SOAP", () => {
  it("wyklikana operacja idzie w konfiguracji, a po zapisie jest adres WSDL", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /trigger-services": () => ({ status: 201, json: { ...HOOK, kind: "soap", token: "S", hook_path: "/api/soap/S" } }),
      "GET /trigger-services": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Zamówienia");
    await user.click(screen.getByRole("radio", { name: /SOAP/ }));
    await user.type(screen.getByRole("textbox", { name: /Zdarzenie/ }), "zamowienie");
    await user.click(screen.getByRole("radio", { name: "Operacje" }));
    await user.type(screen.getByLabelText("Nazwa operacji"), "Zloz");
    await user.type(screen.getByLabelText("Nazwa pola"), "numer");
    await saveForm(user);
    expect(await screen.findByLabelText("Adres WSDL")).toHaveValue(`${window.location.origin}/api/soap/S?wsdl`);
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ config: { contract: { source: "manual", operations: [{ name: "Zloz", fields: [{ name: "numer", type: "string", required: true }] }] } } });
  });

  it("test odbiornika wysyła kopertę, nie JSON", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/s1": () => ({ json: { ...HOOK, id: "s1", kind: "soap", config: {} } }),
      "GET /trigger-services/s1/soap-example": () => ({ json: { operations: [{ name: "Zloz", envelope: "<Envelope/>" }] } }),
      "POST /trigger-services/s1/test-soap": () => ({ status: 202, json: { event_id: "e1", duplicate: false } }),
      "GET /trigger-services/s1/events": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/triggers/s1/test" });
    await waitFor(() => expect(screen.getByLabelText("Koperta SOAP")).toHaveValue("<Envelope/>"));
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/trigger-services/s1/test-soap")?.body).toMatchObject({ envelope: "<Envelope/>" }));
  });
});
