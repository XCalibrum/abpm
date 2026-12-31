// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler, saveForm } from "@/test/utils";

const PREVIEW = {
  format: "openapi",
  title: "Zadania",
  base_url: "https://tasks.example.com/api",
  operations: [
    { name: "get_task", title: "Pobierz zadanie", method: "GET", path: "/tasks/{id}", protocol: "rest", read_only: true },
    { name: "create_task", title: "Utwórz zadanie", method: "POST", path: "/tasks", protocol: "rest", read_only: false },
  ],
  total: 2,
  skipped: [],
  truncated: false,
};
const SERVICE = {
  id: "s1",
  name: "Zadania",
  base_url: "https://tasks.example.com/api",
  format: "openapi",
  source_url: "https://tasks.example.com/spec.json",
  credential_id: "c1",
  settings: {
    active_environment: "test",
    environments: {
      test: { base_url: "https://tasks.example.com/api", credential_id: "c1" },
      production: { base_url: "https://prod.example.com/api", credential_id: null },
    },
  },
  timeout_seconds: 30,
  operation_count: 2,
  enabled_count: 2,
  operations: PREVIEW.operations.map((o) => ({ ...o, description: "", enabled: true, input_schema: { type: "object", properties: {} } })),
};
const CRED = { id: "c1", name: "Zadania", kind: "bearer", meta: {}, has_secret: true, created_at: "", rotated_at: null };

function api(extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /services?limit=100": () => ({ json: { items: [], total: 0 } }),
    "GET /credentials?limit=100": () => ({ json: { items: [], total: 0 } }),
    ...extra,
  });
}

describe("Usługi zewnętrzne — kreator", () => {
  it("adres definicji → nowe poświadczenie → zapis i test", async () => {
    const calls = api({
      "POST /services/import/preview": () => ({ json: PREVIEW }),
      "POST /credentials": () => ({ status: 201, json: CRED }),
      "POST /services": () => ({ status: 201, json: SERVICE }),
      "POST /services/s1/test": () => ({ json: { ok: true, message: "Połączenie działa.", status: 200, latency_ms: 12 } }),
      "GET /services/s1": () => ({ json: SERVICE }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services" });
    await user.click(await screen.findByRole("link", { name: "Dodaj usługę" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: "Ścieżka" })).getByRole("link", { name: "Usługi zewnętrzne" })).toHaveAttribute("href", "/config/services");
    await user.type(screen.getByLabelText("Adres definicji (OpenAPI, Swagger, WSDL)"), "https://tasks.example.com/spec.json");
    await user.click(screen.getByRole("button", { name: "Dalej" }));

    expect(await screen.findByText("Zadania: 2 operacji.")).toBeInTheDocument();
    expect(screen.getByLabelText(/Nazwa/)).toHaveValue("Zadania");
    expect(screen.queryByLabelText("Adres usługi")).not.toBeInTheDocument(); // adres z definicji — zaawansowane
    await user.click(screen.getByRole("radio", { name: "Nowe" }));
    await user.click(screen.getByRole("radio", { name: "Token" }));
    await user.type(screen.getByLabelText(/^Token/), "tok-123");
    await user.click(screen.getByRole("button", { name: "Zapisz i sprawdź" }));

    expect(await screen.findByTestId("test-result")).toHaveTextContent("Połączenie działa.");
    const posted = calls.find((c) => c.method === "POST" && c.path === "/services")?.body;
    expect(posted).toEqual({
      source: { url: "https://tasks.example.com/spec.json" },
      name: "Zadania",
      base_url: "https://tasks.example.com/api",
      credential_id: "c1",
      disabled: [],
      settings: {
        active_environment: "test",
        environments: {
          test: { base_url: "https://tasks.example.com/api", credential_id: "c1" },
          production: { base_url: null, credential_id: null },
        },
      },
    });
    expect(calls.find((c) => c.path === "/credentials" && c.method === "POST")?.body).toEqual({ name: "Zadania", kind: "bearer", secret: { token: "tok-123" }, meta: {} });

    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    expect(await screen.findByText("Pobierz zadanie")).toBeInTheDocument(); // ekran usługi
  });

  it("nieudany test pozwala wrócić i zmienić poświadczenia (PATCH, bez drugiej usługi)", async () => {
    let tests = 0;
    const calls = api({
      "POST /services/import/preview": () => ({ json: PREVIEW }),
      "GET /credentials?limit=100": () => ({ json: { items: [CRED], total: 1 } }),
      "POST /services": () => ({ status: 201, json: { ...SERVICE, credential_id: null } }),
      "PATCH /services/s1": () => ({ json: SERVICE }),
      "POST /services/s1/test": () => {
        tests += 1;
        return { json: tests === 1 ? { ok: false, message: "Serwer odpowiada, ale wymaga logowania. Dodaj poświadczenie.", status: 401, latency_ms: 5 } : { ok: true, message: "Połączenie działa.", status: 200, latency_ms: 5 } };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services" });
    await user.click(await screen.findByRole("link", { name: "Dodaj usługę" }));
    await user.click(screen.getByRole("radio", { name: "Wklej definicję" }));
    await user.type(screen.getByLabelText("Definicja (OpenAPI, Swagger, WSDL)"), "openapi: 3.0.0");
    await user.click(screen.getByRole("button", { name: "Dalej" }));
    await user.click(await screen.findByRole("button", { name: "Zapisz i sprawdź" }));
    expect(await screen.findByTestId("test-result")).toHaveTextContent("wymaga logowania");

    await user.click(screen.getByRole("button", { name: "Zmień poświadczenia" }));
    await user.click(screen.getByRole("radio", { name: "Istniejące" }));
    await user.click(screen.getByRole("radio", { name: /^Zadania/ }));
    await user.click(screen.getByRole("button", { name: "Zapisz i sprawdź" }));
    await waitFor(() => expect(screen.getByTestId("test-result")).toHaveTextContent("Połączenie działa."));
    expect(calls.filter((c) => c.method === "POST" && c.path === "/services")).toHaveLength(1);
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ credential_id: "c1" });
  });

  it("tworzy usługę REST ręcznie bez importowania OpenAPI", async () => {
    const manual = {
      ...SERVICE,
      name: "Własne API",
      base_url: "https://api.example.com",
      format: "manual",
      source_url: null,
      credential_id: null,
      settings: {
        active_environment: "test",
        environments: {
          test: { base_url: "https://api.example.com", credential_id: null },
          production: { base_url: null, credential_id: null },
        },
      },
      operations: [],
      operation_count: 0,
      enabled_count: 0,
    };
    const calls = api({
      "POST /services": () => ({ status: 201, json: manual }),
      "POST /services/s1/test": () => ({ json: { ok: true, message: "Połączenie działa.", status: 200, latency_ms: 4 } }),
      "GET /services/s1": () => ({ json: manual }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/new" });
    await user.click(await screen.findByRole("radio", { name: "Ręcznie (REST)" }));
    await user.type(screen.getByLabelText(/Nazwa/), "Własne API");
    await user.type(screen.getByLabelText(/Adres usługi/), "https://api.example.com");
    await user.click(screen.getByRole("button", { name: "Dalej" }));
    await user.click(await screen.findByRole("button", { name: "Zapisz i sprawdź" }));
    expect(await screen.findByTestId("test-result")).toHaveTextContent("Połączenie działa.");
    expect(calls.find((call) => call.method === "POST" && call.path === "/services")?.body).toMatchObject({
      name: "Własne API",
      base_url: "https://api.example.com",
      settings: {
        active_environment: "test",
        environments: {
          test: { base_url: "https://api.example.com", credential_id: null },
          production: { base_url: null, credential_id: null },
        },
      },
    });
    expect(calls.find((call) => call.method === "POST" && call.path === "/services")?.body).not.toHaveProperty("source");
  });

  it("zły adres usługi blokuje przejście dalej, a krok 1 pozwala wrócić", async () => {
    api({
      "POST /services/import/preview": () => ({ json: { format: "openapi", title: "API", base_url: "https://x.example.com", operations: [], total: 0, skipped: [], truncated: false } }),
      "GET /credentials": () => ({ json: { items: [], total: 0 } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/new" });
    await user.type(await screen.findByLabelText(/Adres definicji/), "to nie adres");
    expect(screen.getByRole("button", { name: "Dalej" })).toBeDisabled();
    expect(screen.getByText("Podaj pełny adres z http:// lub https://.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText(/Adres definicji/));
    await user.type(screen.getByLabelText(/Adres definicji/), "https://x.example.com/openapi.json");
    await user.click(screen.getByRole("button", { name: "Dalej" }));
    await user.click(await screen.findByRole("button", { name: /^1.*Definicja/ }));
    expect(await screen.findByLabelText(/Adres definicji/)).toBeInTheDocument();
  });

  it("zły plik definicji pokazuje komunikat i zostaje na pierwszym kroku", async () => {
    api({
      "POST /services/import/preview": () => ({
        status: 422,
        json: { error: { code: "services.import_invalid", message: "Nie rozpoznano definicji. Obsługiwane: OpenAPI 3, Swagger 2 (JSON lub YAML) i WSDL.", issues: [] } },
      }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services" });
    await user.click(await screen.findByRole("link", { name: "Dodaj usługę" }));
    await user.click(screen.getByRole("radio", { name: "Wklej definicję" }));
    await user.type(screen.getByLabelText(/Definicja/), "coś");
    await user.click(screen.getByRole("button", { name: "Dalej" }));
    await waitFor(() => expect(screen.getAllByRole("alert").map((a) => a.textContent).join(" ")).toContain("Nie rozpoznano definicji"));
    expect(screen.getByRole("button", { name: "Dalej" })).toBeInTheDocument();
  });
});

describe("Usługa — szczegóły", () => {
  it("przełącza aktywne środowisko i używa jego adresu", async () => {
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "PATCH /services/s1": (body) => ({
        json: { ...SERVICE, settings: body && (body as { settings: typeof SERVICE.settings }).settings },
      }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    await user.click(await screen.findByRole("radio", { name: "Produkcyjne" }));
    await waitFor(() => expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
      settings: {
        mock: false,
        active_environment: "production",
        environments: SERVICE.settings.environments,
      },
    }));
    expect(await screen.findByRole("button", { name: "Sprawdź połączenie · Produkcyjne" })).toBeInTheDocument();
  });

  it("środowisko bez adresu włącza się dopiero po jego wpisaniu", async () => {
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "PATCH /services/s1": (body) => ({ json: { ...SERVICE, settings: (body as { settings: typeof SERVICE.settings }).settings } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    await user.click(await screen.findByRole("radio", { name: "Preprodukcyjne" }));
    expect(screen.getByRole("radio", { name: "Integracyjne" })).toBeInTheDocument();
    expect(calls.filter((call) => call.method === "PATCH")).toHaveLength(0);
    await user.type(screen.getByLabelText("Adres (Preprodukcyjne)"), "https://preprod.example.com{Enter}");
    await waitFor(() => expect(calls.find((call) => call.method === "PATCH")?.body).toMatchObject({
      settings: { active_environment: "preproduction", environments: { preproduction: { base_url: "https://preprod.example.com" } } },
    }));
  });

  it("środowisko włącza się znacznikiem, a domyślnego i pustego nie da się przełączyć", async () => {
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "PATCH /services/s1": (body) => ({ json: { ...SERVICE, settings: (body as { settings: typeof SERVICE.settings }).settings } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    expect(await screen.findByRole("switch", { name: "Aktywne (Testowe)" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Aktywne (Integracyjne)" })).toBeDisabled();
    const production = screen.getByRole("switch", { name: "Aktywne (Produkcyjne)" });
    expect(production).toHaveAttribute("aria-checked", "true");
    await user.click(production);
    await waitFor(() => expect(calls.find((call) => call.method === "PATCH")?.body).toMatchObject({ settings: { environments: { production: { enabled: false } } } }));
  });

  it("sprawdza połączenie wskazanego środowiska i pokazuje wynik przy nim", async () => {
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "POST /services/s1/test": () => ({ json: { ok: true, message: "Połączenie działa.", status: 200, latency_ms: 3 } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    await user.click(await screen.findByRole("button", { name: "Sprawdź (Produkcyjne)" }));
    expect(await screen.findByTestId("test-result-production")).toHaveTextContent("Połączenie działa.");
    expect(calls.some((call) => call.method === "POST" && call.path === "/services/s1/test?environment=production")).toBe(true);
  });

  it("błędny adres środowiska podświetla pole adresu z komunikatem", async () => {
    api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "PATCH /services/s1": () => ({
        status: 422,
        json: { error: { code: "validation_failed", message: "Popraw adres usługi.", issues: [{ code: "services.base_url", message: "Podaj pełny adres usługi (http:// lub https://).", path: "settings.environments.production.base_url" }] } },
      }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    const field = await screen.findByLabelText("Adres (Produkcyjne)");
    await user.clear(field);
    await user.type(field, "zly{Enter}");
    await waitFor(() => expect(field).toHaveAttribute("aria-invalid", "true"));
    expect(screen.getByLabelText("Adres (Testowe)")).not.toHaveAttribute("aria-invalid");
  });

  it("„Dane z zewnątrz” jest tylko w widoku zaawansowanym i zapisuje się razem z resztą ustawień", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "PATCH /services/s1": (body) => ({ json: { ...SERVICE, settings: (body as { settings: typeof SERVICE.settings }).settings } }),
    });
    renderApp(<App />, { route: "/config/services/s1" });
    const toggle = await screen.findByRole("switch", { name: "Dane z zewnątrz" });
    expect(toggle).toHaveAttribute("aria-checked", "false");
    await userEvent.setup().click(toggle);
    await waitFor(() => expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({ settings: { ...SERVICE.settings, external_data: true } }));
    await waitFor(() => expect(toggle).toHaveAttribute("aria-checked", "true"));
    localStorage.removeItem("abpm.advanced");
  });

  it("dzieli ustawienia na sekcje, a w widoku podstawowym nie pokazuje „Danych z zewnątrz”", async () => {
    api({ "GET /services/s1": () => ({ json: SERVICE }) });
    renderApp(<App />, { route: "/config/services/s1" });
    const config = await screen.findByRole("region", { name: "Konfiguracja" });
    expect(within(screen.getByRole("region", { name: "Podstawowe informacje" })).getByLabelText("Nazwa")).toHaveValue("Zadania");
    expect(within(config).getByText("Domyślne środowisko")).toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Dane z zewnątrz" })).not.toBeInTheDocument();
  });

  it("nagłówki usługi: dodanie zapisuje, usunięcie czyści", async () => {
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "PATCH /services/s1": (body) => ({ json: { ...SERVICE, settings: (body as { settings: typeof SERVICE.settings }).settings } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    await user.click(await screen.findByRole("button", { name: "Dodaj nagłówek" }));
    await user.type(screen.getByLabelText("Nazwa nagłówka"), "X-Api-Version{Enter}");
    await user.type(screen.getByLabelText("Wartość nagłówka"), "2{Enter}");
    await waitFor(() => expect(calls.filter((call) => call.method === "PATCH").at(-1)?.body).toMatchObject({ settings: { headers: { "X-Api-Version": "2" } } }));
    await user.click(screen.getByRole("button", { name: "Usuń nagłówek X-Api-Version" }));
    await waitFor(() => expect(calls.filter((call) => call.method === "PATCH").at(-1)?.body).toMatchObject({ settings: { headers: {} } }));
  });

  it("poświadczenie środowiska wybiera się w oknie", async () => {
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "GET /credentials": () => ({ json: { items: [{ id: "c9", name: "Klucz CRM", kind: "api_key" }], total: 1 } }),
      "PATCH /services/s1": (body) => ({ json: { ...SERVICE, settings: (body as { settings: typeof SERVICE.settings }).settings } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    await user.click(await screen.findByRole("button", { name: /Wybierz: Poświadczenie \(Testowe\)/ }));
    await user.click(await screen.findByRole("radio", { name: /Klucz CRM/ }));
    await waitFor(() => expect((calls.find((call) => call.method === "PATCH")?.body as { settings: typeof SERVICE.settings }).settings.environments.test.credential_id).toBe("c9"));
  });

  it("wyłączenie operacji zapisuje się od razu", async () => {
    const calls = api({
      "GET /services/s1": () => ({ json: SERVICE }),
      "PATCH /services/s1": () => ({ json: { ...SERVICE, operations: SERVICE.operations.map((o) => (o.name === "create_task" ? { ...o, enabled: false } : o)) } }),
    });

    describe("Ręczne operacje REST", () => {
      it("parametry ze ścieżki w klamrach dodają się same jako wymagane", async () => {
        const calls = api({
          "GET /services/s1": () => ({ json: SERVICE }),
          "POST /services/s1/operations": () => ({ status: 201, json: SERVICE }),
        });
        const user = userEvent.setup();
        renderApp(<App />, { route: "/config/services/s1/operations/new" });
        await user.type(await screen.findByLabelText("Identyfikator operacji"), "get_note");
        await user.type(screen.getByLabelText("Nazwa"), "Pobierz notatkę");
        fireEvent.change(screen.getByLabelText(/Ścieżka endpointu/), { target: { value: "/tasks/{id}/notes/{note}" } });
        expect(screen.getAllByLabelText(/Nazwa API/)).toHaveLength(2);
        await saveForm(user);
        await waitFor(() => expect(calls.find((call) => call.method === "POST" && call.path === "/services/s1/operations")?.body).toMatchObject({
          operation: {
            path: "/tasks/{id}/notes/{note}",
            params: [
              { name: "id", location: "path", required: true },
              { name: "note", location: "path", required: true },
            ],
          },
        }));
      });

      it("zapisuje parametry oraz schematy i przykłady odpowiedzi sukcesu i błędu", async () => {
        const calls = api({
          "GET /services/s1": () => ({ json: SERVICE }),
          "POST /services/s1/operations": () => ({ status: 201, json: SERVICE }),
        });
        const user = userEvent.setup();
        renderApp(<App />, { route: "/config/services/s1/operations/new" });
        await user.type(await screen.findByLabelText("Identyfikator operacji"), "get_task_manual");
        await user.type(screen.getByLabelText("Nazwa"), "Pobierz zadanie ręcznie");
        await user.type(screen.getByLabelText("Ścieżka endpointu"), "/tasks/{id}");
        await user.click(screen.getByRole("button", { name: "Dodaj parametr" }));
        await user.type(screen.getByLabelText("Nazwa API"), "id");
        await user.click(screen.getByRole("radio", { name: "Ścieżka" }));
        fireEvent.change(screen.getByLabelText("Schemat odpowiedzi poprawnej (JSON Schema)"), { target: { value: '{"type":"object","properties":{"id":{"type":"string"}}}' } });
        fireEvent.change(screen.getByLabelText("Przykład odpowiedzi poprawnej (JSON)"), { target: { value: '{"id":"42"}' } });
        fireEvent.change(screen.getByLabelText("Schemat odpowiedzi błędnej (JSON Schema)"), { target: { value: '{"type":"object","properties":{"error":{"type":"string"}}}' } });
        fireEvent.change(screen.getByLabelText("Przykład odpowiedzi błędnej (JSON)"), { target: { value: '{"error":"Not found"}' } });
        await saveForm(user);
        await waitFor(() => expect(calls.find((call) => call.method === "POST" && call.path === "/services/s1/operations")?.body).toMatchObject({
          name: "get_task_manual",
          operation: {
            protocol: "rest",
            method: "GET",
            path: "/tasks/{id}",
            params: [{ name: "id", location: "path", required: true, schema: { type: "string" } }],
            response_schema: { type: "object", properties: { id: { type: "string" } } },
            response_example: { id: "42" },
            error_schema: { type: "object", properties: { error: { type: "string" } } },
            error_example: { error: "Not found" },
          },
        }));
      });
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1" });
    const toggle = await screen.findByRole("switch", { name: "Włącz operację Utwórz zadanie" });
    await user.click(toggle);
    await waitFor(() => expect(screen.getByRole("switch", { name: "Włącz operację Utwórz zadanie" })).toHaveAttribute("aria-checked", "false"));
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ operations: { create_task: { enabled: false } } });
    expect(screen.getByText("tylko odczyt")).toBeInTheDocument();
  });

  it("lista usług prowadzi do szczegółów", async () => {
    const calls = api({ "GET /services?limit=100": () => ({ json: { items: [SERVICE], total: 1 } }), "GET /services/s1": () => ({ json: SERVICE }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services" });
    const serviceList = await screen.findByRole("list", { name: "Usługi zewnętrzne" });
    const serviceLink = within(serviceList).getByRole("link", { name: /^Zadania/ });
    expect(serviceLink).toHaveAttribute("href", "/config/services/s1");
    await user.click(serviceLink);
    expect(await screen.findByRole("heading", { name: "Zadania" })).toBeInTheDocument();
    expect(await screen.findByRole("switch", { name: "Włącz operację Pobierz zadanie" })).toBeInTheDocument();
    expect(calls.some((call) => call.path === "/services/s1")).toBe(true);
  });

  it("kafelek usługi pokazuje aktywne środowisko, produkcja ma wyróżnioną plakietkę", async () => {
    const prod = { ...SERVICE, id: "s2", name: "Płatności", settings: { ...SERVICE.settings, mock: false, active_environment: "production" } };
    const local = { ...SERVICE, id: "s3", name: "Magazyn", settings: { ...SERVICE.settings, mock: true } };
    api({ "GET /services?limit=100": () => ({ json: { items: [prod, local], total: 2 } }) });
    renderApp(<App />, { route: "/config/services" });
    const list = await screen.findByRole("list", { name: "Usługi zewnętrzne" });
    const badges = Array.from(list.querySelectorAll("[data-environment]")).map((el) => el.getAttribute("data-environment"));
    expect(badges.sort()).toEqual(["local", "production"]);
    expect(list.querySelector('[data-environment="production"]')).toHaveClass("bg-danger");
  });
});

describe("Usługi zewnętrzne — przykłady MOCK", () => {
  const EXAMPLES = [
    { name: "zaakceptowany", status: 200, body: { RequestStatus: "20" }, when_field: "", when_equals: "" },
    { name: "odrzucony", status: 200, body: { RequestStatus: "90" }, when_field: "body.AmountCreditLimit", when_equals: "2000.00" },
  ];
  const MOCK_SERVICE = {
    ...SERVICE,
    settings: { ...SERVICE.settings, mock: true, mock_active: {} },
    operations: [{ ...SERVICE.operations[0], name: "credit", title: "Credit check", params: [], body_schema: null, body_required: false, response_schema: null, response_example: null, error_schema: null, error_example: null, mock_examples: EXAMPLES }],
  };

  it("karta usługi nie ma wyboru przykładów, a przy operacji pokazuje wybrany przykład MOCK", async () => {
    api({ "GET /services/s1": () => ({ json: { ...MOCK_SERVICE, settings: { ...MOCK_SERVICE.settings, mock_active: { credit: "odrzucony" } } } }) });
    renderApp(<App />, { route: "/config/services/s1" });
    expect(await screen.findByText("MOCK: odrzucony")).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: /zaakceptowany/ })).not.toBeInTheDocument();
  });

  it("przykład MOCK wybiera się na widoku operacji i zapisuje w ustawieniach usługi", async () => {
    const user = userEvent.setup();
    const calls = api({
      "GET /services/s1": () => ({ json: MOCK_SERVICE }),
      "PUT /services/s1/operations/credit": () => ({ json: MOCK_SERVICE }),
      "PATCH /services/s1": () => ({ json: MOCK_SERVICE }),
    });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    const group = await screen.findByRole("radiogroup", { name: "Przykład zwracany przy włączonym MOCK" });
    await user.click(within(group).getByRole("radio", { name: /odrzucony/ }));
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")).toBeTruthy());
    const patch = calls.find((c) => c.method === "PATCH");
    expect((patch?.body as { settings: { mock_active: Record<string, string> } }).settings.mock_active).toEqual({ credit: "odrzucony" });
  });

  it("edytor operacji pokazuje przykłady i wysyła je z regułą", async () => {
    const user = userEvent.setup();
    const calls = api({
      "GET /services/s1": () => ({ json: MOCK_SERVICE }),
      "PUT /services/s1/operations/credit": () => ({ json: MOCK_SERVICE }),
    });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    expect(await screen.findAllByLabelText("Nazwa")).toHaveLength(2);
    expect(screen.getAllByLabelText("Reguła: wartość")[1]).toHaveValue("2000.00");
    await user.click(screen.getByRole("switch", { name: "Operacja włączona" }));
    await saveForm(user);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")?.body as { mock_examples: { name: string; when_equals: string; body: unknown }[] };
    expect(body.mock_examples.map((m) => m.name)).toEqual(["zaakceptowany", "odrzucony"]);
    expect(body.mock_examples[1]?.body).toEqual({ RequestStatus: "90" });
  });

  it("klasa skutku: wczytana, zmieniona i wysłana", async () => {
    const user = userEvent.setup();
    const service = { ...MOCK_SERVICE, operations: MOCK_SERVICE.operations.map((o) => ({ ...o, read_only: false, effect_class: "compensable" })) };
    const calls = api({
      "GET /services/s1": () => ({ json: service }),
      "PUT /services/s1/operations/credit": () => ({ json: service }),
    });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    const group = await screen.findByRole("radiogroup", { name: "Czy skutek da się cofnąć" });
    await waitFor(() => expect(within(group).getByRole("radio", { name: /^Wyrównywalny/ })).toBeChecked());
    await user.click(within(group).getByRole("radio", { name: /^Nieodwracalny/ }));
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ read_only: false, effect_class: "irreversible" }));
  });

  it("poczekalnia: tylko dla nieodwracalnej, wczytana, zmieniona i zerowana po zmianie klasy", async () => {
    const user = userEvent.setup();
    const service = { ...MOCK_SERVICE, operations: MOCK_SERVICE.operations.map((o) => ({ ...o, read_only: false, effect_class: "irreversible", hold_minutes: 5 })) };
    const calls = api({ "GET /services/s1": () => ({ json: service }), "PUT /services/s1/operations/credit": () => ({ json: service }) });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    const field = await screen.findByRole("spinbutton", { name: "Czas czekania w minutach" });
    expect(field).toHaveValue(5);
    await user.clear(field);
    await user.type(field, "15");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ effect_class: "irreversible", hold_minutes: 15 }));
  });

  it("poczekalnia znika razem z klasą nieodwracalną", async () => {
    const user = userEvent.setup();
    const service = { ...MOCK_SERVICE, operations: MOCK_SERVICE.operations.map((o) => ({ ...o, read_only: false, effect_class: "irreversible", hold_minutes: 5 })) };
    const calls = api({ "GET /services/s1": () => ({ json: service }), "PUT /services/s1/operations/credit": () => ({ json: service }) });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    await screen.findByRole("spinbutton", { name: "Czas czekania w minutach" });
    await user.click(within(screen.getByRole("radiogroup", { name: "Czy skutek da się cofnąć" })).getByRole("radio", { name: /^Odwracalny/ }));
    expect(screen.queryByRole("spinbutton", { name: "Czas czekania w minutach" })).not.toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ effect_class: "reversible", hold_minutes: 0 }));
  });

  it("operacja tylko odczytu nie pyta o skutek", async () => {
    const service = { ...MOCK_SERVICE, operations: MOCK_SERVICE.operations.map((o) => ({ ...o, read_only: true })) };
    api({ "GET /services/s1": () => ({ json: service }) });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    expect(await screen.findByRole("switch", { name: "Operacja tylko odczytu" })).toBeChecked();
    expect(screen.queryByRole("radiogroup", { name: "Czy skutek da się cofnąć" })).not.toBeInTheDocument();
  });

  it("ważność odczytu: wczytana z licznikiem, zmieniona i wysłana", async () => {
    const user = userEvent.setup();
    const service = { ...MOCK_SERVICE, operations: MOCK_SERVICE.operations.map((o) => ({ ...o, read_only: true, fresh_seconds: 60 })) };
    const calls = api({
      "GET /services/s1": () => ({ json: service }),
      "GET /services/s1/traces": () => ({ json: { items: [{ operation: "credit", hits: 3, reads: 9 }] } }),
      "PUT /services/s1/operations/credit": () => ({ json: service }),
    });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    const field = await screen.findByRole("spinbutton", { name: "Czas w sekundach" });
    await waitFor(() => expect(field).toHaveValue(60));
    expect(await screen.findByText("Obsłużone wcześniejszym wynikiem: 3 z 12 odczytów")).toBeInTheDocument();
    await user.clear(field);
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ read_only: true, fresh_seconds: 0 }));
  });

  it("operacja zapisu nie ma ważności odczytu", async () => {
    const service = { ...MOCK_SERVICE, operations: MOCK_SERVICE.operations.map((o) => ({ ...o, read_only: false })) };
    api({ "GET /services/s1": () => ({ json: service }) });
    renderApp(<App />, { route: "/config/services/s1/operations/credit/edit" });
    expect(await screen.findByRole("radiogroup", { name: "Czy skutek da się cofnąć" })).toBeInTheDocument();
    expect(screen.queryByRole("spinbutton", { name: "Czas w sekundach" })).not.toBeInTheDocument();
  });
});
