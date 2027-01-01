// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { typed } from "../FreeQueryPage";
import { matchParams } from "../QueryParams";
import { highlightQuery, suggestQuery } from "../queryText";

const SYSTEM = {
  id: "analyst.baza",
  label: { pl: "Baza próbna", en: "Sample database" },
  language: "sql",
  example: "SELECT 1",
  keywords: [],
  commands: { resources: ["SELECT lista"], describe: ["SELECT kolumny"] },
  guide: { pl: "Pisz w dialekcie próbnym.", en: "Write in the sample dialect." },
  guide_custom: "",
  fields: [
    { key: "host", label: { pl: "Serwer", en: "Server" }, type: "text", required: true },
    { key: "port", label: { pl: "Port", en: "Port" }, type: "number", required: true, default: 5432 },
  ],
  credentials: ["basic"],
  credential_required: false,
};
const ANALYST = { id: "analyst", name: "Analyst", version: "0.1.0", description: { pl: "Bazy danych" } };
const op = (name: string, title: string, mode: string, extra = {}) => ({
  name, title, description: "", method: "GET", path: "", protocol: "query", read_only: true, enabled: true, input_schema: {}, params: [], body_schema: null, body_required: false,
  response_schema: null, response_example: null, error_schema: null, error_example: null, query: { mode, text: "", max_rows: 200 }, ...extra,
});
const env = (base_url: string | null, options = {}) => ({ base_url, credential_id: null, enabled: !!base_url, options });
const SERVICE = {
  id: "s1", name: "Hurtownia", base_url: "baza://db:5432", format: "connector", source_url: null, credential_id: null, timeout_seconds: 30, operation_count: 2, enabled_count: 2,
  settings: { active_environment: "test", mock: false, mock_active: {}, connector: "analyst.baza", environments: { test: env("baza://db:5432", { host: "db", port: 5432 }), integration: env(null), preproduction: env(null), production: env(null) } },
  operations: [op("zapytanie", "Zapytanie", "free"), op("zasoby", "Lista tabel", "catalog")],
};
const check = (body: unknown) => {
  const text = (body as { text: string }).text;
  const params = [...text.matchAll(/:(\w+)/g)].map((m) => m[1]);
  const bad = text.includes("ZLE");
  return { json: { ok: !bad, problems: bad ? [{ message: "Błąd składni.", line: 1, column: 1 }] : [], read_only: !text.startsWith("DELETE"), params, formatted: text } };
};
const base = {
  "GET /me": () => ({ json: ADMIN }),
  "GET /credentials": () => ({ json: { items: [], total: 0 } }),
  "GET /services/connectors": () => ({ json: { items: [SYSTEM] } }),
  "GET /services/s1": () => ({ json: SERVICE }),
  "POST /services/connectors/analyst.baza/check": check,
};

describe("Treść zapytania", () => {
  it("koloruje parametr, a nie rzutowanie ani napis", () => {
    const kinds = highlightQuery("SELECT a::text FROM b WHERE c = :x AND d = ':y'", "sql")[0]!;
    expect(kinds.filter((k) => k.kind === "param").map((k) => k.text)).toEqual([":x"]);
    expect(highlightQuery('{"a": "{{x}}"}', "json")[0]!.filter((k) => k.kind === "param").map((k) => k.text)).toEqual(['"{{x}}"']);
    expect(highlightQuery("HGETALL k:{{id}}", "command")[0]!.map((k) => k.kind)).toEqual(["keyword", "plain", "param"]);
  });

  it("podpowiada słowa języka i tabele, ale nie w napisie", () => {
    expect(suggestQuery("sel", 3, "sql", []).items).toEqual(["SELECT"]);
    expect(suggestQuery("SELECT * FROM zam", 17, "sql", ["zamowienia"]).items).toEqual(["zamowienia"]);
    expect(suggestQuery("SELECT 'sel", 11, "sql", []).items).toEqual([]);
    expect(suggestQuery('{"$ma', 5, "json", ["$match", "$max"]).items).toEqual(["$match", "$max"]);
  });

  it("parametry idą za treścią i zachowują opis", () => {
    const first = matchParams(["a", "b"], []);
    const named = first.map((p) => (p.name === "a" ? { ...p, label: "Miasto" } : p));
    expect(matchParams(["c", "a"], named).map((p) => [p.name, p.label])).toEqual([["c", ""], ["a", "Miasto"]]);
    expect(matchParams(["a", "b"], named)).toBe(named);
    expect([typed("12"), typed("1.5"), typed('"12"'), typed("007"), typed("true"), typed("Łódź")]).toEqual([12, 1.5, "12", "007", true, "Łódź"]);
  });
});

describe("Usługa: system z dodatku", () => {
  it("nowa usługa: pola z łącznika, wartości domyślne i brak wymaganego pola", async () => {
    const user = userEvent.setup();
    const calls = mockApi({ ...base, "POST /services": () => ({ status: 201, json: SERVICE }) });
    renderApp(<App />, { route: "/config/services/new" });
    await user.click(await screen.findByRole("radio", { name: "Baza danych lub system" }));
    await user.type(await screen.findByLabelText(/^Nazwa/), "Hurtownia");
    expect(screen.getByLabelText(/^Port/)).toHaveValue(5432);
    await user.type(screen.getByLabelText(/^Serwer/), "db");
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/services")?.body).toEqual({ name: "Hurtownia", credential_id: null, connector: { id: "analyst.baza", options: { host: "db", port: 5432 } } }));
  });

  it("środowisko zapisuje pola połączenia dopiero, gdy są komplet", async () => {
    const user = userEvent.setup();
    const calls = mockApi({ ...base, "PATCH /services/s1": () => ({ json: SERVICE }) });
    renderApp(<App />, { route: "/config/services/s1" });
    const host = await screen.findByDisplayValue("db");
    await user.clear(host);
    await user.tab();
    expect(await screen.findByText("Uzupełnij wymagane pola połączenia.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    await user.type(host, "db2");
    await user.tab();
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const sent = calls.find((c) => c.method === "PATCH")!.body as { settings: typeof SERVICE.settings };
    expect(sent.settings.environments.test.options).toEqual({ host: "db2", port: 5432 });
    expect(screen.queryByText("Nagłówki")).not.toBeInTheDocument();
  });

  it("nowe zapytanie: sprawdzanie, parametr z treści, próba i zapis", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      ...base,
      "POST /services/s1/query": () => ({ json: { columns: [{ name: "miasto", type: "" }], rows: [{ miasto: "Łódź" }], row_count: 1, truncated: false } }),
      "POST /services/s1/operations": () => ({ status: 201, json: SERVICE }),
    });
    renderApp(<App />, { route: "/config/services/s1/operations/new" });
    const box = await screen.findByRole("textbox", { name: "Zapytanie" });
    await user.type(box, "ZLE");
    expect(await screen.findByText("Linia 1: Błąd składni.", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Wywołaj|Uruchom/ })).toBeDisabled();
    await user.clear(box);
    await user.click(box);
    await user.paste("SELECT * FROM a WHERE m = :m");
    expect(await screen.findByText("Zapytanie jest poprawne i tylko czyta dane", {}, { timeout: 3000 })).toBeInTheDocument();
    await user.type(await screen.findByLabelText(/^m \*$|^m/), "Łódź");
    await user.click(screen.getByRole("button", { name: /Wywołaj|Uruchom/ }));
    expect(await screen.findByRole("cell", { name: "Łódź" })).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/services/s1/query")?.body).toEqual({ text: "SELECT * FROM a WHERE m = :m", params: { m: "Łódź" } });
    await user.type(screen.getByRole("textbox", { name: /^Nazwa/ }), "Z miasta");
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/services/s1/operations")).toBe(true));
    const sent = calls.find((c) => c.path === "/services/s1/operations")!.body as { name: string; operation: { query: unknown; params: { name: string; location: string }[] } };
    expect(sent.name).toBe("z_miasta");
    expect(sent.operation.query).toEqual({ mode: "saved", text: "SELECT * FROM a WHERE m = :m", max_rows: 200 });
    expect(sent.operation.params[0]).toMatchObject({ name: "m", location: "bind", required: true });
  });

  it("dowolne zapytanie: liczba zostaje liczbą, a treść można zapisać jako operację", async () => {
    const user = userEvent.setup();
    const calls = mockApi({ ...base, "POST /services/s1/operations/zapytanie/call": () => ({ json: { status: 200, body: { columns: [], rows: [], row_count: 0, truncated: false } } }) });
    renderApp(<App />, { route: "/config/services/s1/operations/zapytanie" });
    await user.click(await screen.findByRole("textbox", { name: "Zapytanie" }));
    await user.paste("SELECT * FROM a WHERE nr = :nr");
    await user.type(await screen.findByLabelText(/^nr/, {}, { timeout: 3000 }), "7");
    await user.click(screen.getByRole("button", { name: /Wywołaj|Uruchom/ }));
    await waitFor(() => expect(calls.find((c) => c.path.endsWith("/call"))?.body).toEqual({ args: { query: "SELECT * FROM a WHERE nr = :nr", params: { nr: 7 } } }));
    await user.click(screen.getByRole("button", { name: "Zapisz jako operację" }));
    expect(await screen.findByDisplayValue("SELECT * FROM a WHERE nr = :nr")).toBeInTheDocument();
  });
});

describe("Pomoc AI i opis operacji", () => {
  it("AI pisze zapytanie, okno pokazuje instrukcję systemu, a Cofnij przywraca poprzednią treść", async () => {
    const user = userEvent.setup();
    const calls = mockApi({ ...base, "POST /services/s1/assist-query": () => ({ json: { text: "SELECT miasto FROM zamowienia", problems: [] } }) });
    renderApp(<App />, { route: "/config/services/s1/operations/new" });
    await user.click(await screen.findByRole("button", { name: "Asystent AI: Zapytanie" }));
    expect(await screen.findByText("Pisz w dialekcie próbnym.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Zmień instrukcję w Ustawieniach" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Polecenie dla AI"), "pokaż miasta{Enter}");
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Zapytanie" })).toHaveValue("SELECT miasto FROM zamowienia"));
    expect(calls.find((c) => c.path === "/services/s1/assist-query")!.body).toEqual({ instruction: "pokaż miasta", text: "", locale: "pl", read_only: false, no_params: false });
    await user.click(screen.getByRole("button", { name: "Cofnij" }));
    expect(screen.getByRole("textbox", { name: "Zapytanie" })).toHaveValue("");
  });

  it("operacja bez własnego zapytania mówi, co robi, i pokazuje prawdziwe polecenia", async () => {
    mockApi(base);
    renderApp(<App />, { route: "/config/services/s1/operations/zasoby/edit" });
    expect(await screen.findByText("SELECT lista")).toBeInTheDocument();
    expect(screen.getByText("SELECT kolumny")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Wypróbuj" })).toHaveAttribute("href", "/config/services/s1/operations/zasoby");
  });

  it("kafelek usługi mówi, jaki to system", async () => {
    mockApi({ ...base, "GET /services": () => ({ json: { items: [SERVICE], total: 1 } }) });
    renderApp(<App />, { route: "/config/services" });
    expect(await screen.findByText("Baza próbna")).toBeInTheDocument();
  });
});

describe("Instrukcje AI w ustawieniach dodatku", () => {
  it("instrukcję zmienia się osobno dla systemu i można przywrócić domyślną", async () => {
    const user = userEvent.setup();
    const item = (value: object) => ({ key: "services.query_guides", kind: "texts", value, default: {}, advanced: false });
    const calls = mockApi({
      ...base,
      "GET /settings": () => ({ json: { items: [item({})] } }),
      "GET /addons": () => ({ json: { installed: [ANALYST], available: [] } }),
      "PUT /settings/services.query_guides": (body: unknown) => ({ json: item((body as { value: object }).value) }),
    });
    renderApp(<App />, { route: "/settings?tab=addons" });
    const field = await screen.findByLabelText("Instrukcja dla AI");
    expect(field).toHaveValue("Pisz w dialekcie próbnym.");
    await user.clear(field);
    await user.type(field, "Zawsze sortuj.");
    await user.tab();
    const sent = () => calls.filter((c) => c.method === "PUT").map((c) => (c.body as { value: object }).value);
    await waitFor(() => expect(sent()).toEqual([{ "analyst.baza": "Zawsze sortuj." }]));
    await user.click(await screen.findByRole("button", { name: "Przywróć domyślną" }));
    await waitFor(() => expect(sent().at(-1)).toEqual({}));
  });
});

describe("Polecenia listy tabel w ustawieniach dodatku", () => {
  it("administrator zmienia polecenie systemu i przywraca domyślne", async () => {
    const user = userEvent.setup();
    const item = (custom: string) => ({ key: "tables", label: { pl: "Lista tabel", en: "List of tables" }, hint: { pl: "Kolumny wyniku.", en: "Result columns." }, language: "sql", default: "SELECT lista", custom });
    const sent: string[] = [];
    mockApi({
      ...base,
      "GET /settings": () => ({ json: { items: [] } }),
      "GET /addons": () => ({ json: { installed: [ANALYST], available: [] } }),
      "GET /services/connectors": () => ({ json: { items: [{ ...SYSTEM, catalog: [item("")] }, { ...SYSTEM, id: "inny.baza", label: { pl: "Obca baza" } }] } }),
      "PUT /services/connectors/analyst.baza/catalog/tables": (body: unknown) => {
        const text = (body as { text: string }).text.trim();
        sent.push(text);
        if (text.startsWith("DELETE")) return { status: 422, json: { error: { code: "validation", message: "Polecenie ma tylko czytać dane." } } };
        return { json: { ...SYSTEM, commands: { resources: [text || "SELECT lista"], describe: [] }, catalog: [item(text === "SELECT lista" ? "" : text)] } };
      },
    });
    renderApp(<App />, { route: "/settings?tab=addons" });
    const field = await screen.findByRole("textbox", { name: "Lista tabel" });
    expect(field).toHaveValue("SELECT lista");
    await user.clear(field);
    await user.type(field, "DELETE x");
    await user.tab();
    expect(await screen.findByText("Polecenie ma tylko czytać dane.")).toBeInTheDocument();
    await user.clear(field);
    await user.type(field, "SELECT moje");
    await user.tab();
    await user.click(await screen.findByRole("button", { name: "Przywróć domyślną" }));
    await waitFor(() => expect(sent).toEqual(["DELETE x", "SELECT moje", ""]));
    // systemy innego dodatku nie stoją w sekcji Analyst
    expect(screen.queryByText("Obca baza")).toBeNull();
  });

  it("operacja listy tabel prowadzi administratora do Ustawień", async () => {
    mockApi({ ...base, "GET /services/connectors": () => ({ json: { items: [{ ...SYSTEM, catalog: [{ key: "tables", label: { pl: "Lista tabel" }, hint: {}, language: "sql", default: "SELECT lista", custom: "" }] }] } }) });
    renderApp(<App />, { route: "/config/services/s1/operations/zasoby" });
    expect(await screen.findByRole("link", { name: "Zmień polecenia w Ustawieniach" })).toBeInTheDocument();
    expect(screen.getByText("SELECT lista")).toBeInTheDocument();
  });
});
