// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { setLook } from "@/shared/look";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";

const ITEMS = [
  { key: "agents.default_model", kind: "choice", value: "sonnet", default: "sonnet", advanced: false, choices: ["sonnet", "opus", "haiku"] },
  { key: "agents.default_runtime", kind: "choice", value: "claude-cli", default: "claude-cli", advanced: false, choices: ["claude-cli", "copilot-cli", "openai-compatible"] },
  { key: "runtime.max_parallel_runs", kind: "int", value: 2, default: 2, advanced: true, minimum: 1, maximum: 10 },
  { key: "runtime.run_timeout_minutes", kind: "int", value: 30, default: 30, advanced: true, minimum: 1, maximum: 240 },
  { key: "runtime.claude_cli_path", kind: "path", value: "", default: "", advanced: true },
  { key: "runtime.copilot_cli_path", kind: "path", value: "", default: "", advanced: true },
  { key: "runtime.copilot_default_model", kind: "text", value: "", default: "", advanced: false },
  { key: "runtime.openai_base_url", kind: "url", value: "https://api.test/v1", default: "", advanced: false },
  { key: "runtime.openai_credential_id", kind: "text", value: "", default: "", advanced: false },
  { key: "runtime.openai_default_model", kind: "text", value: "", default: "", advanced: false },
  { key: "runtime.assist_runtime", kind: "choice", value: "claude-cli", default: "claude-cli", advanced: false, choices: ["claude-cli", "copilot-cli", "openai-compatible"] },
  { key: "runtime.assist_model", kind: "text", value: "haiku", default: "haiku", advanced: false },
  { key: "processes.system_runtime", kind: "choice", value: "", default: "", advanced: false, choices: ["", "claude-cli", "copilot-cli", "openai-compatible"] },
  { key: "processes.system_model", kind: "text", value: "", default: "", advanced: false },
  { key: "processes.default_error_process_id", kind: "text", value: "", default: "", advanced: false },
  { key: "external_api.channels.desktop", kind: "bool", value: true, default: true, advanced: false },
  { key: "external_api.channels.mail", kind: "bool", value: true, default: true, advanced: false },
  { key: "external_api.channels.salesforce", kind: "bool", value: true, default: true, advanced: false },
];
const READY = { installed: true, ready: true, path: "C:/u/.local/bin/claude.exe", version: "2.1.330", logged_in: true, auth_method: "claude.ai", subscription: "max", problem: null };
const CLAUDE_MODELS = ["sonnet", "opus", "haiku"].map((id) => ({ id, label: id[0]!.toUpperCase() + id.slice(1), detail: "" }));
const COPILOT_MODELS = ["claude-sonnet-5.5", "gpt-6.1-sol", "kimi-k3", "gpt-6.1-mini", "claude-opus-5"].map((id) => ({ id, label: id, detail: "" }));

function api(extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
    "GET /settings": () => ({ json: { items: ITEMS } }),
    "GET /settings/claude-cli": () => ({ json: READY }),
    "GET /settings/cursor-cli": () => ({ json: { ...READY, path: "C:/u/agent.cmd", version: "2026.11.22", subscription: null } }),
    "GET /settings/copilot-cli": () => ({ json: { ...READY, path: "C:/u/copilot.exe", version: "1.0.103", subscription: null } }),
    "GET /credentials": () => ({ json: { items: [], total: 0 } }),
    ...extra,
  });
}

const models = (runtime: string, items: unknown[], problem: string | null = null): Record<string, Handler> => ({
  [`GET /models?runtime=${runtime}&limit=5`]: () => ({ json: { items: items.slice(0, 5), total: items.length, problem } }),
});

describe("Ustawienia", () => {
  it("karta Gotowe paczki i integracje: włącza pobieranie katalogu i pokazuje stan", async () => {
    const saved: unknown[] = [];
    api({
      "GET /addons": () => ({ json: { installed: [], available: [] } }),
      "GET /mcp/portal?limit=1": () => ({ json: { items: [], total: 0, online: false, fetched_at: null, error: null, stale: false } }),
      "PUT /settings/packs.online": (b) => (saved.push(b), { json: { key: "packs.online", kind: "bool", value: true, default: false, advanced: false } }),
    });
    renderApp(<App />, { route: "/settings?tab=addons" });
    const card = await screen.findByRole("region", { name: "Gotowe paczki i integracje" });
    expect(await within(card).findByTestId("packs-state")).toHaveTextContent("pobieranie wyłączone");
    await userEvent.click(within(card).getByRole("switch", { name: "Pobieraj katalog gotowych paczek z internetu" }));
    await waitFor(() => expect(saved).toEqual([{ value: true }]));
  });

  it("O programie w zakładce System: wersja, właściciel praw i warunki licencji, bez linku przed startem portalu", async () => {
    api({
      "GET /about": () => ({ json: { version: "0.1.0", licensor: "Calibrum Sp. z o.o.", noncommercial: "PolyForm Noncommercial 1.0.0", commercial_price_eur_year: 120, portal_url: "" } }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "System" });
    expect(card).toHaveTextContent("XBPM 0.1.0, właściciel praw: Calibrum Sp. z o.o.");
    expect(card).toHaveTextContent("120 EUR netto rocznie");
    expect(within(card).queryByRole("link")).not.toBeInTheDocument();
  });

  it("O programie: historia wersji i aktualizacja z GitHuba, sprawdzana sama po wejściu", async () => {
    const user = userEvent.setup();
    const posted: string[] = [];
    api({
      "GET /about": () => ({ json: { version: "0.0.5", licensor: "Calibrum Sp. z o.o.", noncommercial: "PolyForm", commercial_price_eur_year: 120, portal_url: "", history: [{ version: "0.0.5", date: "2026-12-09", pl: "Poprawki poczty", en: "Mail fixes" }] } }),
      "GET /update": () => ({ json: { current: "0.0.5", latest: "0.0.6", available: true, source_install: true, changes: [{ version: "0.0.6", date: "2026-12-10", pl: "Wersjonowanie", en: "Versioning" }] } }),
      "POST /update": () => (posted.push("x"), { json: { from: "0.0.5", to: "0.0.6", files: 3, restart_required: true } }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "System" });
    expect(card).toHaveTextContent("Historia wersji");
    expect(await within(card).findByText(/Dostępna wersja 0.0.6/)).toBeInTheDocument();
    expect(card).toHaveTextContent("Wersjonowanie");
    expect(within(card).queryByRole("button", { name: "Sprawdź aktualizacje" })).not.toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Zaktualizuj do 0.0.6" }));
    expect(await within(card).findByText(/Zaktualizowano do wersji 0.0.6/)).toBeInTheDocument();
    expect(posted).toHaveLength(1);
  });

  it("O programie: instalacja z kreatora pozwala wskazać plik ZIP, a zwykła nie pokazuje przycisku", async () => {
    const user = userEvent.setup();
    const sent: File[] = [];
    api({
      "GET /about": () => ({ json: { version: "0.0.5", licensor: "Calibrum Sp. z o.o.", noncommercial: "PolyForm", commercial_price_eur_year: 120, portal_url: "", installer: true } }),
      "POST /update/archive": (body) => (sent.push((body as FormData).get("file") as File), { status: 202, json: { restarting: true, bytes: 3 } }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "System" });
    expect(within(card).getByRole("button", { name: "Zaktualizuj z pliku ZIP" })).toBeInTheDocument();
    const input = card.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(input, new File(["zip"], "xbpm.zip", { type: "application/zip" }));
    expect(await within(card).findByText(/Aktualizacja trwa/)).toBeInTheDocument();
    expect(sent[0]?.name).toBe("xbpm.zip");
  });

  it("O programie: podczas aktualizacji pokazuje etap, a po nieudanej konkretny powód", async () => {
    let status: Record<string, string> = { state: "running", step: "node" };
    api({
      "GET /about": () => ({ json: { version: "0.0.5", licensor: "Calibrum Sp. z o.o.", noncommercial: "PolyForm", commercial_price_eur_year: 120, portal_url: "", installer: true } }),
      "GET /update/status": () => ({ json: status }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "System" });
    expect(await within(card).findByText(/Pobieram nowszy Node\.js/, undefined, { timeout: 5000 })).toBeInTheDocument();
    status = { state: "failed", code: "node_old", min: "22.0", current: "20.1.0" };
    expect(await within(card).findByText(/wymaga Node\.js 22\.0 lub nowszego \(teraz 20\.1\.0\)/, undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(within(card).queryByText(/Aktualizacja trwa/)).not.toBeInTheDocument();
  }, 15000);

  it("Uruchamianie z komputerem: przełącznik pokazuje stan z systemu i go zmienia, a zwykła instalacja go nie ma", async () => {
    const user = userEvent.setup();
    const sent: unknown[] = [];
    api({
      "GET /autostart": () => ({ json: { supported: true, enabled: true, kind: "task", note: null } }),
      "PUT /autostart": (body) => (sent.push(body), { json: { supported: true, enabled: false, kind: null, note: null } }),
    });
    const { unmount } = renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "Uruchamianie z komputerem" });
    const toggle = within(card).getByRole("switch", { name: "Uruchamiaj XBPM po restarcie komputera" });
    expect(toggle).toBeChecked();
    await user.click(toggle);
    await waitFor(() => expect(sent).toEqual([{ enabled: false }]));
    await waitFor(() => expect(toggle).not.toBeChecked());
    unmount();

    api({
      "GET /about": () => ({ json: { version: "0.1.0", licensor: "Calibrum Sp. z o.o.", noncommercial: "PolyForm", commercial_price_eur_year: 120, portal_url: "" } }),
      "GET /autostart": () => ({ json: { supported: false, enabled: false, kind: null, note: null } }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    await screen.findByRole("region", { name: "System" });
    expect(screen.queryByRole("region", { name: "Uruchamianie z komputerem" })).not.toBeInTheDocument();
  });

  it("domyślny proces obsługi błędów: wybór zapisuje identyfikator procesu", async () => {
    const saved: unknown[] = [];
    api({
      "GET /processes": () => ({ json: { items: [{ id: "p9", name: "Obsługa błędów" }] } }),
      "PUT /settings/processes.default_error_process_id": (b) => (saved.push(b), { json: { ...ITEMS[ITEMS.length - 1], value: "p9" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=processes" });
    await user.click(await screen.findByRole("button", { name: "Wybierz: Domyślny proces obsługi błędów" }));
    await user.click(await within(await screen.findByRole("dialog")).findByRole("radio", { name: /Obsługa błędów/ }));
    await waitFor(() => expect(saved).toEqual([{ value: "p9" }]));
  });

  it("motyw i widok zaawansowany są w zakładce System; widok zaawansowany odsłania wersję, limity i ścieżkę CLI", async () => {
    api({
      "GET /processes": () => ({ json: { items: [] } }),
      "PUT /settings/ui.theme": (body) => ({ json: { key: "ui.theme", kind: "choice", value: (body as { value: string }).value, default: "light", advanced: false, choices: ["light", "dark", "system"] } }),
    });
    const user = userEvent.setup();
    const { unmount } = renderApp(<App />, { route: "/settings?tab=system" });
    await user.click(await screen.findByRole("radio", { name: "Ciemny" }));
    await waitFor(() => expect(document.documentElement).toHaveClass("dark"));
    expect(screen.queryByTestId("app-version")).not.toBeInTheDocument();

    await user.click(screen.getByRole("switch", { name: "Widok zaawansowany" }));
    expect(await screen.findByTestId("app-version")).toHaveTextContent("0.1.0");
    await user.click(screen.getByRole("tab", { name: "Procesy / Przebiegi" }));
    expect(await screen.findByLabelText("Równoległe uruchomienia agentów")).toHaveValue(2);
    await user.click(screen.getByRole("tab", { name: "CLI" }));
    expect(await screen.findByLabelText("Ścieżka do Claude CLI")).toBeInTheDocument();

    unmount();
    renderApp(<App />, { route: "/settings?tab=system" });
    expect(await screen.findByRole("switch", { name: "Widok zaawansowany" })).toHaveAttribute("aria-checked", "true");
    await user.click(await screen.findByRole("radio", { name: "Jasny" }));
    await waitFor(() => expect(document.documentElement).not.toHaveClass("dark"));
  });

  it("podmenu: zakładki CLI (z podzakładkami Claude, Copilot, Cursor, API OpenAI), Procesy / Przebiegi i System", async () => {
    localStorage.setItem("abpm.advanced", "1");
    api({ ...models("claude-cli", CLAUDE_MODELS) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=copilot" });
    const tabs = await screen.findByRole("tablist", { name: "Ustawienia" });
    expect(within(tabs).getAllByRole("tab").map((t) => t.textContent)).toEqual(["CLI", "Procesy / Przebiegi", "Optymalizacja", "Logowanie", "Poczta", "Języki", "Dodatki", "System"]);
    expect(screen.getByRole("tab", { name: "CLI" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("radio", { name: "Copilot" })).toBeChecked();
    await user.click(screen.getByRole("radio", { name: "Cursor" }));
    expect(await screen.findByTestId("cursor-cli-status")).toHaveTextContent("Gotowe · wersja 2026.11.22");
    expect(screen.getByRole("radio", { name: "API zgodne z OpenAI" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "System" }));
    expect(await screen.findByRole("region", { name: "Nowi agenci" })).toBeInTheDocument();
  });

  it("System: styl graficzny (morski albo neuronowy) zapisuje się jako ustawienie systemowe", async () => {
    const calls = api({ "PUT /settings/ui.look": (body) => ({ json: { key: "ui.look", kind: "choice", value: (body as { value: string }).value, default: "sea", advanced: false, choices: ["sea", "neuro"] } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=system" });
    await user.click(await screen.findByRole("button", { name: "Wybierz: Motyw i maskotki" }));
    await user.click(screen.getByRole("radio", { name: "Neuronowy (profesjonalny)" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")).toEqual({ method: "PUT", path: "/settings/ui.look", body: { value: "neuro" } }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Wybierz: Motyw i maskotki" })).toHaveTextContent("Neuronowy (profesjonalny)"));
    setLook("sea");
  });

  it("Modele AI: przy nowych agentach, Asystencie AI i AI poola systemowego widać wykonawcę i model", async () => {
    localStorage.setItem("abpm.advanced", "1");
    api({ ...models("claude-cli", CLAUDE_MODELS) });
    renderApp(<App />, { route: "/settings?tab=system" });
    expect(await screen.findByTestId("ai-new-agents-uses")).toHaveTextContent("Claude CLI · sonnet");
    expect(screen.getByTestId("ai-assist-uses")).toHaveTextContent("Claude CLI · haiku");
    expect(screen.getByTestId("ai-process-uses")).toHaveTextContent("Claude CLI · haiku");
    const process = screen.getByRole("region", { name: "AI ścieżki systemowej" });
    expect(within(process).getByRole("radio", { name: "Jak Asystent AI" })).toBeChecked();
  });

  it("zmiana wykonawcy nowych agentów zapisuje ustawienie", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const calls = api({
      ...models("claude-cli", CLAUDE_MODELS),
      ...models("copilot-cli", COPILOT_MODELS),
      "PUT /settings/agents.default_runtime": (body) => ({ json: { ...ITEMS[1], value: (body as { value: string }).value } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=system" });
    const section = await screen.findByRole("region", { name: "Nowi agenci" });
    await user.click(within(section).getByRole("radio", { name: "Copilot CLI" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")).toEqual({ method: "PUT", path: "/settings/agents.default_runtime", body: { value: "copilot-cli" } }));
  });

  it("Asystent AI: zmiana wykonawcy zapisuje go i czyści model, potem model z listy wykonawcy", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const assist = (key: string) => (body: unknown) => ({ json: { ...ITEMS.find((i) => i.key === key)!, value: (body as { value: string }).value } });
    const calls = api({
      ...models("claude-cli", CLAUDE_MODELS),
      ...models("copilot-cli", COPILOT_MODELS),
      "GET /models?runtime=copilot-cli&limit=50": () => ({ json: { items: COPILOT_MODELS, total: 5, problem: null } }),
      "PUT /settings/runtime.assist_runtime": assist("runtime.assist_runtime"),
      "PUT /settings/runtime.assist_model": assist("runtime.assist_model"),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=system" });
    const section = await screen.findByRole("region", { name: "Asystent AI" });
    await user.click(within(section).getByRole("radio", { name: "Copilot CLI" }));
    await waitFor(() =>
      expect(calls.filter((c) => c.method === "PUT")).toEqual([
        { method: "PUT", path: "/settings/runtime.assist_runtime", body: { value: "copilot-cli" } },
        { method: "PUT", path: "/settings/runtime.assist_model", body: { value: "" } },
      ]),
    );
    await user.click(await within(section).findByRole("button", { name: "Wybierz: Model Asystenta AI" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("radio", { name: "kimi-k3" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)).toEqual({ method: "PUT", path: "/settings/runtime.assist_model", body: { value: "kimi-k3" } }));
    expect(screen.getByTestId("ai-assist-uses")).toHaveTextContent("Copilot CLI · kimi-k3");
  });

  it("Claude CLI: zmiana domyślnego modelu zapisuje ustawienie", async () => {
    const calls = api({
      ...models("claude-cli", CLAUDE_MODELS),
      "PUT /settings/agents.default_model": (body) => ({ json: { ...ITEMS[0], value: (body as { value: string }).value } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=claude" });
    const opus = await screen.findByRole("radio", { name: "Opus" });
    await user.click(opus);
    await waitFor(() => expect(opus).toHaveAttribute("aria-checked", "true"));
    expect(calls.find((c) => c.method === "PUT")).toEqual({ method: "PUT", path: "/settings/agents.default_model", body: { value: "opus" } });
  });

  it("wygląd ośmiornicy ustawia się osobno w zakładce każdego wykonawcy i zapisuje do jego klucza", async () => {
    const item = (key: string, value: string) => ({ key, kind: "choice", value, default: value, advanced: false });
    const calls = api({
      ...models("copilot-cli", COPILOT_MODELS),
      "PUT /settings/ui.octopus.copilot-cli.accessory": (body) => ({ json: item("ui.octopus.copilot-cli.accessory", (body as { value: string }).value) }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=copilot" });
    const glasses = await screen.findByRole("radio", { name: "Okulary" });
    await user.click(glasses);
    await waitFor(() => expect(glasses).toHaveAttribute("aria-checked", "true"));
    expect(calls.find((c) => c.method === "PUT")).toEqual({ method: "PUT", path: "/settings/ui.octopus.copilot-cli.accessory", body: { value: "glasses" } });
    expect(document.querySelector("svg[data-accessory='glasses']")).not.toBeNull();
  });

  it("Copilot CLI: stan z wersją i wybór modelu z długiej listy w oknie z szukaniem", async () => {
    const calls = api({
      ...models("copilot-cli", COPILOT_MODELS),
      "GET /models?runtime=copilot-cli&limit=50": () => ({ json: { items: COPILOT_MODELS, total: 5, problem: null } }),
      "GET /models?runtime=copilot-cli&limit=50&q=kimi": () => ({ json: { items: [COPILOT_MODELS[2]], total: 1, problem: null } }),
      "PUT /settings/runtime.copilot_default_model": (body) => ({ json: { ...ITEMS[6], value: (body as { value: string }).value } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=copilot" });
    expect(await screen.findByTestId("copilot-cli-status")).toHaveTextContent("Gotowe · wersja 1.0.103");
    expect(screen.getByTestId("model-value")).toHaveTextContent("nie wybrano");
    await user.click(screen.getByRole("button", { name: "Wybierz: Domyślny model" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("radio", { name: "gpt-6.1-sol" })).toBeInTheDocument();
    await user.type(within(dialog).getByRole("textbox", { name: "Szukaj modelu" }), "kimi");
    await user.click(await within(dialog).findByRole("radio", { name: "kimi-k3" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")).toEqual({ method: "PUT", path: "/settings/runtime.copilot_default_model", body: { value: "kimi-k3" } }));
  });

  it("API OpenAI: brak listy modeli = powód i wpisanie nazwy ręcznie; stan OpenHands i uwaga o izolacji", async () => {
    const calls = api({
      "GET /settings/openhands": () => ({ json: { installed: false, ready: false, path: null, version: null, logged_in: false, auth_method: null, subscription: null, problem: "Zainstaluj OpenHands na serwerze XBPM." } }),
      "GET /models?runtime=openai-compatible&limit=5": () => ({ json: { items: [], total: 0, problem: "Dostawca nie udostępnia listy modeli (błąd 404). Wpisz nazwę modelu ręcznie." } }),
      "GET /models?runtime=openai-compatible&limit=50": () => ({ json: { items: [], total: 0, problem: "Dostawca nie udostępnia listy modeli (błąd 404). Wpisz nazwę modelu ręcznie." } }),
      "GET /models?runtime=openai-compatible&limit=50&q=gpt-x": () => ({ json: { items: [], total: 0, problem: null } }),
      "PUT /settings/runtime.openai_default_model": (body) => ({ json: { ...ITEMS[9], value: (body as { value: string }).value } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=openai" });
    await screen.findByDisplayValue("https://api.test/v1"); // ustawienia wczytane (zmiana adresu odświeża listę modeli)
    expect(await screen.findByText(/wykonuje OpenHands na serwerze XBPM/)).toBeInTheDocument();
    expect(await screen.findByTestId("openhands-status")).toHaveTextContent("Zainstaluj OpenHands");
    await user.click(await screen.findByRole("button", { name: "Wybierz: Domyślny model" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(/Wpisz nazwę modelu ręcznie/)).toBeInTheDocument();
    await user.type(within(dialog).getByRole("textbox", { name: "Szukaj modelu" }), "gpt-x");
    await user.click(await within(dialog).findByRole("radio", { name: "Użyj nazwy „gpt-x”" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ value: "gpt-x" }));
  });

  it("API OpenAI: poświadczenie wybiera się w oknie z szukaniem", async () => {
    const cred = { id: "c1", name: "Klucz OpenAI", kind: "api_key" };
    const calls = api({
      "GET /settings/openhands": () => ({ json: READY }),
      "GET /models?runtime=openai-compatible&limit=5": () => ({ json: { items: [], total: 0, problem: null } }),
      "GET /credentials?limit=100": () => ({ json: { items: [cred], total: 1 } }),
      "GET /credentials?folder_id=root&limit=20&offset=0": () => ({ json: { items: [cred], total: 1 } }),
      "PUT /settings/runtime.openai_credential_id": (body) => ({ json: { ...ITEMS[8], value: (body as { value: string }).value } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=openai" });
    expect(screen.queryByRole("radio", { name: /Klucz OpenAI/ })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Wybierz: Klucz API (poświadczenie)" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("radio", { name: /Klucz OpenAI/ }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")).toEqual({ method: "PUT", path: "/settings/runtime.openai_credential_id", body: { value: "c1" } }));
  });

  it("błąd walidacji liczby pokazuje się przy polu", async () => {
    localStorage.setItem("abpm.advanced", "1");
    api({
      "PUT /settings/runtime.max_parallel_runs": () => ({
        status: 422,
        json: { error: { code: "settings.invalid_value", message: "Ta wartość nie jest dozwolona. Liczba musi być z zakresu 1–10.", issues: [] } },
      }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=processes" });
    const field = await screen.findByLabelText("Równoległe uruchomienia agentów");
    await waitFor(() => expect(field).toHaveValue(2));
    await user.clear(field);
    await user.type(field, "99{Enter}");
    expect((await screen.findAllByText(/Liczba musi być z zakresu 1–10/)).length).toBeGreaterThan(0);
    expect(field).toHaveAttribute("aria-invalid", "true");
  });

  it("pokazuje gotowe Claude CLI z wersją", async () => {
    api({ ...models("claude-cli", CLAUDE_MODELS) });
    renderApp(<App />, { route: "/settings?tab=claude" });
    expect(await screen.findByTestId("claude-cli-status")).toHaveTextContent("Gotowe · wersja 2.1.330");
  });

  it("niezalogowane CLI mówi, co zrobić, a „Sprawdź” odpytuje ponownie", async () => {
    let n = 0;
    const calls = api({
      ...models("claude-cli", CLAUDE_MODELS),
      "GET /settings/claude-cli": () => {
        n += 1;
        return { json: n === 1 ? { ...READY, ready: false, logged_in: false, problem: "Zaloguj Claude CLI na serwerze XBPM poleceniem: claude login." } : READY };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=claude" });
    expect(await screen.findByText(/claude login/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sprawdź: Claude CLI" }));
    expect(await screen.findByTestId("claude-cli-status")).toHaveTextContent("Gotowe");
    expect(calls.filter((c) => c.path === "/settings/claude-cli")).toHaveLength(2);
  });
});

describe("Dane z XBPM w Ustawieniach", () => {
  it("model osadzeń zapisuje się, stan indeksu widać, przebudowa odświeża liczby", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const saved: unknown[] = [];
    let rebuilt = false;
    api({
      "GET /processes": () => ({ json: { items: [] } }),
      "GET /objects/vector-index": () => ({ json: { records: 5, indexed: 4, with_vectors: 0, updated_at: null, error: null } }),
      "POST /objects/vector-index/rebuild": () => ((rebuilt = true), { json: { records: 5, indexed: 5, with_vectors: 5, updated_at: "2026-11-28T10:00:00+00:00", error: null } }),
      "PUT /settings/objects.embedding_model": (b) => (saved.push(b), { json: { key: "objects.embedding_model", kind: "text", value: "nomic-embed-text", default: "", advanced: false } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "Dane z XBPM" });
    expect(await within(card).findByText("jeszcze nie")).toBeInTheDocument();
    expect(within(card).getByText("Bez modelu osadzeń agenci szukają w rekordach po słowach.")).toBeInTheDocument();
    const field = within(card).getByLabelText(/Model osadzeń/);
    await user.type(field, "nomic-embed-text");
    await user.tab();
    await waitFor(() => expect(saved).toEqual([{ value: "nomic-embed-text" }]));
    await user.click(within(card).getByRole("button", { name: "Przebuduj indeks" }));
    await waitFor(() => expect(rebuilt).toBe(true));
    expect(await within(card).findAllByText("5")).toHaveLength(3);
  });
});
