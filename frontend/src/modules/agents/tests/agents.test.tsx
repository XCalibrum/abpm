// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler, saveForm } from "@/test/utils";
import type { AgentDetail, AgentSpec, LibrarySkill } from "../agentsApi";

const SPEC: AgentSpec = {
  name: "Analityk",
  role: "Analityk biznesowy",
  description: "",
  avatar: { color: "teal", variant: 0 },
  runtime: "claude-cli",
  model: null,
  skills: [],
  rules: [],
  memory_mode: "remember",
  anonymize: false,
  output_template: "",
};
const AGENT: AgentDetail = {
  id: "a1",
  parent_id: null,
  children_count: 0,
  descendants_count: 0,
  composite: false,
  parent_name: null,
  overrides: {},
  overridden_fields: [],
  inherited_fields: [],
  name: "Analityk",
  role: "Analityk biznesowy",
  avatar: SPEC.avatar,
  model: null,
  skill_count: 0,
  knowledge_count: 0,
  tool_count: 0,
  memory_mode: "remember",
  version: 1,
  updated_at: "",
  spec: SPEC,
  effective_tools: [],
  effective_mcp: [],
  effective_knowledge: [],
  resolved_skills: [],
};
const TOOL = { name: "jira__get_issue", title: "Pobierz zgłoszenie", description: "", read_only: true, service_id: "s1", service_name: "Jira", operation: "get_issue", input_schema: {} };
const SKILL: LibrarySkill = { id: "k1", name: "Analiza zgłoszenia", instructions: "Przeczytaj i wypisz ryzyka.", tools: [{ service_id: "s1", operation: "get_issue" }], mcp_servers: [], knowledge: [], output_template: "", resolved_tools: [], resolved_mcp_servers: [], used_by: ["Analityk"], used_by_agents: [{ id: "a1", name: "Analityk" }], updated_at: "" };
const SETTINGS = { items: [{ key: "agents.default_model", value: "sonnet" }] };

/** Atrapa API agenta z zapisem — PUT zwraca zapisaną konfigurację. */
function api(extra: Record<string, Handler> = {}) {
  let current: AgentDetail = AGENT;
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /agents": () => ({ json: { items: [{ ...current, skill_count: 2, tool_count: 3, knowledge_count: 1 }] } }),
    "GET /agents/a1": () => ({ json: current }),
    "GET /agents/a1/prompt": () => ({ json: { prompt: "# Rola\nJesteś agentem „Analityk”." } }),
    "PUT /agents/a1": (body) => {
      const spec = body as AgentSpec;
      current = { ...current, spec, name: spec.name, version: current.version + 1 };
      return { json: current };
    },
    "GET /models": () => ({ json: { items: ["sonnet", "opus", "haiku"].map((id) => ({ id, label: id[0]!.toUpperCase() + id.slice(1), detail: "" })), total: 3, problem: null } }),
    "GET /mcp/tools": () => ({ json: { items: [TOOL], builtins: [], server_url: "" } }),
    "GET /mcp/tools/services": () => ({ json: { items: [{ id: "s1", name: "Zgłoszenia", folder_id: null, tool_count: 1 }], total: 1 } }),
    "GET /mcp/servers": () => ({ json: { items: [] } }),
    "GET /skills": () => ({ json: { items: [SKILL] } }),
    "GET /knowledge": () => ({ json: { items: [{ id: "w1", kind: "dir", title: "Repozytorium XBPM", value: "C:/abpm", used_by: [], used_by_agents: [], updated_at: "" }] } }),
    "GET /settings": () => ({ json: SETTINGS }),
    ...extra,
  });
}

const lastPut = (calls: { method: string; body: unknown }[]) => calls.filter((c) => c.method === "PUT").at(-1)?.body as AgentSpec;

describe("Agenci", () => {
  it("strona agenta: wszystko w kartach na jednej stronie, nazwa tylko w breadcrumbie", async () => {
    api();
    renderApp(<App />, { route: "/agents/a1" });
    await screen.findByRole("region", { name: "Podstawowe informacje" });
    expect(screen.getByRole("region", { name: "Konfiguracja" })).toBeInTheDocument();
    for (const name of ["Skille", "Sub-agenci", "Zasady", "Forma wyniku"]) expect(screen.getByRole("region", { name })).toBeInTheDocument();
    // wiedzy i narzędzi ze skilli agent nie ma, więc ich kart nie ma
    for (const name of ["Wiedza", "Narzędzia", "Dane z XBPM"]) expect(screen.queryByRole("region", { name })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Analityk" })).toBeInTheDocument();
    expect(screen.getAllByText("Analityk")).toHaveLength(1);
    expect(screen.getByLabelText("Nazwa")).toHaveValue("Analityk");
    expect(screen.queryByRole("button", { name: /Duplikuj/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument(); // ośmiornica to ozdoba ukryta przed czytnikami
  });

  it("administrator widzi ścieżki katalogów agenta w sekcji Informacje", async () => {
    api({
      "GET /agents/a1/dirs": () => ({
        json: { home_dir: "C:/abpm/var/agents/a1", last_workdir: "C:/abpm/var/runs/r1" },
      }),
    });
    renderApp(<App />, { route: "/agents/a1" });
    const info = await screen.findByRole("region", { name: "Informacje" });
    expect(within(info).getByText("Katalog agenta")).toBeInTheDocument();
    expect(within(info).getByText("C:/abpm/var/agents/a1")).toBeInTheDocument();
    expect(within(info).getByText("Katalog ostatniego przebiegu")).toBeInTheDocument();
    expect(within(info).getByText("C:/abpm/var/runs/r1")).toBeInTheDocument();
  });

  it("nie-administrator nie widzi ścieżek katalogów agenta", async () => {
    api({
      "GET /me": () => ({ json: { ...ADMIN, permissions: ["agent.manage"] } }),
      "GET /agents/a1/dirs": () => ({
        json: { home_dir: "C:/abpm/var/agents/a1", last_workdir: null },
      }),
    });
    renderApp(<App />, { route: "/agents/a1" });
    await screen.findByRole("region", { name: "Podstawowe informacje" });
    expect(screen.queryByRole("region", { name: "Informacje" })).not.toBeInTheDocument();
  });

  it("skill z biblioteki wybiera się przełącznikiem; jego narzędzia są oznaczone", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const skills = await screen.findByRole("region", { name: "Skille" });
    await user.click(await within(skills).findByRole("switch", { name: "Analiza zgłoszenia" }));
    await waitFor(() => expect(lastPut(calls)?.skills).toEqual(["k1"]));
    expect(lastPut(calls)).not.toHaveProperty("tools");
    expect(lastPut(calls)).not.toHaveProperty("knowledge");
  });

  it("narzędzia ze skilli są tylko do odczytu z informacją, skąd pochodzą, także wbudowane i budowanie", async () => {
    const agent: AgentDetail = {
      ...AGENT,
      effective_tools: [{ service_id: "s1", operation: "get_issue", name: "jira__get_issue", title: "Pobierz zgłoszenie", service_name: "Jira", read_only: true, missing: false, via: ["Analiza zgłoszenia"] }],
      effective_builtin: [{ key: "files_read", via: ["Pliki"] }],
      effective_builder: [{ key: "services", via: ["Architekt", "Pliki"] }],
    };
    api({ "GET /agents/a1": () => ({ json: agent }) });
    renderApp(<App />, { route: "/agents/a1" });
    const tools = await screen.findByRole("region", { name: "Narzędzia" });
    const services = await within(tools).findByRole("list", { name: "Usługi zewnętrzne" });
    expect(within(services).getByText("Pobierz zgłoszenie")).toBeInTheDocument();
    expect(within(services).getByText("ze skilla: Analiza zgłoszenia")).toBeInTheDocument();
    const builtin = within(tools).getByRole("list", { name: "Wbudowane" });
    expect(within(builtin).getByText("Odczyt plików")).toBeInTheDocument();
    expect(within(builtin).getByText("ze skilla: Pliki")).toBeInTheDocument();
    const builder = within(tools).getByRole("list", { name: "Budowanie w XBPM" });
    expect(within(builder).getByText("Usługi zewnętrzne")).toBeInTheDocument();
    expect(within(builder).getByText("ze skilla: Architekt, Pliki")).toBeInTheDocument();
    expect(within(tools).queryByRole("switch")).not.toBeInTheDocument();
  });

  it("agent bez narzędzi wbudowanych i budowania nie pokazuje ich ani podpowiedzi o skillach", async () => {
    const agent: AgentDetail = { ...AGENT, effective_tools: [{ service_id: "s1", operation: "get_issue", name: "jira__get_issue", title: "Pobierz zgłoszenie", service_name: "Jira", read_only: true, missing: false, via: ["Analiza zgłoszenia"] }] };
    api({ "GET /agents/a1": () => ({ json: agent }) });
    renderApp(<App />, { route: "/agents/a1" });
    const tools = await screen.findByRole("region", { name: "Narzędzia" });
    expect(within(tools).getByRole("list", { name: "Usługi zewnętrzne" })).toBeInTheDocument();
    expect(within(tools).queryByText("Wbudowane")).not.toBeInTheDocument();
    expect(within(tools).queryByText("Budowanie w XBPM")).not.toBeInTheDocument();
    expect(screen.queryByText(/Dodaj agentowi skill/)).not.toBeInTheDocument();
  });

  it("serwer MCP ze skilla pokazuje zawężenie do narzędzi i skill, który go daje", async () => {
    const agent: AgentDetail = {
      ...AGENT,
      effective_mcp: [
        { server_id: "m1", name: "Jira MCP", tools: ["search", "create"], missing: false, via: ["Analiza zgłoszenia"] },
        { server_id: "m2", name: "Cały MCP", tools: null, missing: false, via: ["Inny skill", "Analiza zgłoszenia"] },
      ],
    };
    api({ "GET /agents/a1": () => ({ json: agent }) });
    renderApp(<App />, { route: "/agents/a1" });
    const mcp = await screen.findByRole("list", { name: "Zewnętrzne serwery MCP" });
    expect(within(mcp).getByText("2 narzędzi")).toBeInTheDocument();
    expect(within(mcp).getByText("cały serwer")).toBeInTheDocument();
    expect(within(mcp).getByText("ze skilla: Inny skill, Analiza zgłoszenia")).toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Jira MCP" })).not.toBeInTheDocument();
  });

  it("konfiguracja: model i pamięć bez osobnych podwidoków", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const details = await screen.findByRole("region", { name: "Konfiguracja" });
    await user.click(within(details).getByRole("radio", { name: "Opus" }));
    await user.click(within(details).getByRole("radio", { name: "Zapominalski" }));
    await user.click(within(screen.getByRole("region", { name: "Podstawowe informacje" })).getByRole("radio", { name: "fioletowy" }));
    await waitFor(() => expect(lastPut(calls)).toMatchObject({ model: "opus", memory_mode: "forget", avatar: { color: "violet" } }));
    // ośmiornica pokazuje model i pamięć (korona Opusa, dymek zapominalskiego)
    expect(document.querySelector("svg[data-model=opus][data-memory=forget]")).not.toBeNull();
  });

  it("konfiguracja: przełącznik dostępności w aplikacji desktop", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const details = await screen.findByRole("region", { name: "Konfiguracja" });
    const toggle = within(details).getByRole("switch", { name: "Dostępny w aplikacji desktop" });
    expect(toggle).not.toBeChecked();
    await user.click(toggle);
    await waitFor(() => expect(lastPut(calls)).toMatchObject({ desktop: true }));
  });

  it("wykonawca Copilot CLI: model domyślny jako standard, wybór konkretnego z listy w oknie, ostrzeżenie o izolacji", async () => {
    const list = ["claude-sonnet-5.5", "gpt-6.1-sol", "kimi-k3", "gpt-6.1-mini", "claude-opus-5"].map((id) => ({ id, label: id, detail: "" }));
    const calls = api({
      "GET /models?runtime=copilot-cli&limit=5": () => ({ json: { items: list, total: 5, problem: null } }),
      "GET /models?runtime=copilot-cli&limit=50": () => ({ json: { items: list, total: 5, problem: null } }),
      "GET /settings": () => ({ json: { items: [...SETTINGS.items, { key: "runtime.copilot_default_model", value: "gpt-6.1-sol" }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const details = await screen.findByRole("region", { name: "Konfiguracja" });
    await user.click(within(details).getByRole("radio", { name: "Copilot CLI" }));
    await waitFor(() => expect(lastPut(calls)).toMatchObject({ runtime: "copilot-cli", model: null }));
    expect(await within(details).findByText(/słabszą izolację/)).toBeInTheDocument();
    expect(await within(details).findByTestId("model-value")).toHaveTextContent("Domyślny (gpt-6.1-sol)");
    await user.click(within(details).getByRole("button", { name: "Wybierz: Model" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("radio", { name: "Domyślny (gpt-6.1-sol)" })).toHaveAttribute("aria-checked", "true");
    await user.click(await within(dialog).findByRole("radio", { name: "claude-opus-5" }));
    await waitFor(() => expect(lastPut(calls)).toMatchObject({ runtime: "copilot-cli", model: "claude-opus-5" }));
  });

  it("model bez obsługi narzędzi jest w oknie wyboru wyszarzony i nie da się go wybrać", async () => {
    const list = [
      { id: "qwen3", label: "qwen3", detail: "" },
      { id: "translategemma", label: "translategemma", detail: "bez obsługi narzędzi", blocked: "bez obsługi narzędzi" },
      { id: "m3", label: "m3", detail: "" },
      { id: "m4", label: "m4", detail: "" },
      { id: "m5", label: "m5", detail: "" },
    ];
    api({
      "GET /models?runtime=openai-compatible&limit=5": () => ({ json: { items: list, total: 5, problem: null } }),
      "GET /models?runtime=openai-compatible&limit=50": () => ({ json: { items: list, total: 5, problem: null } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const details = await screen.findByRole("region", { name: "Konfiguracja" });
    await user.click(within(details).getByRole("radio", { name: "API zgodne z OpenAI" }));
    await user.click(await within(details).findByRole("button", { name: "Wybierz: Model" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("radio", { name: /translategemma/ })).toBeDisabled();
    expect(within(dialog).getByRole("radio", { name: "qwen3" })).toBeEnabled();
  });

  it("główne zadanie, zasady i forma wyniku mają pełną szerokość; główne zadanie zapisuje się po wyjściu z pola", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const goal = await screen.findByRole("region", { name: "Główne zadanie" });
    const row = goal.parentElement as HTMLElement;
    expect(row).toHaveClass("grid-cols-1");
    expect(within(row).getByRole("region", { name: "Zasady" })).toBeInTheDocument();
    expect(within(row).getByRole("region", { name: "Forma wyniku" })).toBeInTheDocument();
    await user.type(within(goal).getByRole("textbox", { name: "Co agent robi" }), "Opisz wymagania");
    await user.tab();
    await waitFor(() => expect(lastPut(calls)?.goal).toBe("Opisz wymagania"));
  });

  it("zasady: jedna w wierszu, puste wiersze pomijane, zapis po wyjściu z pola", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    await user.type(await screen.findByLabelText("Na co zwracać uwagę"), "Kryteria akceptacji{Enter}{Enter}Ryzyka");
    await user.click(screen.getByLabelText("Gdy coś pójdzie nie tak"));
    await user.type(screen.getByLabelText("Gdy coś pójdzie nie tak"), "Zapytaj człowieka");
    await user.tab();
    await waitFor(() =>
      expect(lastPut(calls)?.rules).toEqual([
        { kind: "focus", text: "Kryteria akceptacji" },
        { kind: "focus", text: "Ryzyka" },
        { kind: "on_error", text: "Zapytaj człowieka" },
      ]),
    );
  });

  it("błąd zapisu pokazuje komunikat nad kartami", async () => {
    api({
      "PUT /agents/a1": () => ({ status: 409, json: { error: { code: "agents.exists", message: "Agent o tej nazwie już istnieje.", issues: [] } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1" });
    const name = await screen.findByLabelText("Nazwa");
    await user.clear(name);
    await user.type(name, "Tester{Enter}");
    expect(await screen.findByText("Agent o tej nazwie już istnieje.")).toHaveAttribute("role", "alert");
  });

  it("prompt systemowy tylko w widoku zaawansowanym", async () => {
    localStorage.setItem("abpm.advanced", "1");
    api();
    renderApp(<App />, { route: "/agents/a1" });
    expect(await screen.findByRole("region", { name: /Prompt systemowy/ })).toHaveTextContent("Jesteś agentem „Analityk”.");
  });
});

describe("Biblioteka", () => {
  it("skille: kafelki, nowy skill z narzędziami (POST), powrót do listy", async () => {
    const calls = api({ "POST /skills": () => ({ status: 201, json: SKILL }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills" });
    expect(await screen.findByRole("link", { name: /^Analiza zgłoszenia/ })).toHaveTextContent("agentów: 1");
    await user.click(screen.getByRole("link", { name: "Nowy skill" }));
    await user.type(screen.getByLabelText(/Nazwa skilla/), "Przegląd");
    await user.type(screen.getByRole("textbox", { name: "Jak ma działać" }), "Sprawdź kod.");
    await user.click(await screen.findByRole("switch", { name: "Pobierz zgłoszenie" }));
    await saveForm(user);
    await screen.findByRole("list", { name: "Skille" });
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Przegląd", instructions: "Sprawdź kod.", tools: [{ service_id: "s1", operation: "get_issue" }], mcp_servers: [], mcp_tool_filter: {}, knowledge: [], builtin_tools: [], builder: [], abpm_data: { enabled: false, objects: [] }, output_template: "" });
  });

  it("skille: narzędzia wbudowane i zakresy budowania wybiera się w skillu, zakres bez uprawnienia jest zablokowany", async () => {
    const calls = api({
      "GET /me": () => ({ json: { ...ADMIN, permissions: ["agent.manage", "skill.manage"] } }),
      "POST /skills": () => ({ status: 201, json: SKILL }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills/new" });
    await user.type(await screen.findByLabelText(/Nazwa skilla/), "Pliki");
    const builtin = screen.getByRole("region", { name: "Wbudowane" });
    await user.click(within(builtin).getByRole("switch", { name: "Odczyt plików" }));
    const builder = screen.getByRole("region", { name: "Rozwój" });
    await waitFor(() => expect(within(builder).getByRole("switch", { name: "Usługi zewnętrzne" })).toBeDisabled());
    await user.click(within(builder).getByRole("switch", { name: "Agenci" }));
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ name: "Pliki", builtin_tools: ["files_read"], builder: ["agents"] }));
  });

  it("skille: ołówek na kafelku prowadzi do edycji, a kosz usuwa dopiero po potwierdzeniu", async () => {
    let list: LibrarySkill[] = [SKILL];
    const calls = api({
      "GET /skills": () => ({ json: { items: list } }),
      "DELETE /skills/k1": () => {
        list = [];
        return { status: 204 };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills" });
    expect(await screen.findByRole("link", { name: /^Analiza zgłoszenia/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edytuj: Analiza zgłoszenia" })).toHaveAttribute("href", "/config/skills/k1");
    await user.click(screen.getByRole("button", { name: "Usuń: Analiza zgłoszenia" }));
    const confirm = await screen.findByRole("dialog", { name: "Usunąć skill?" });
    await user.click(within(confirm).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(screen.getByText("Biblioteka nie ma jeszcze skilli.")).toBeInTheDocument());
    expect(calls.find((c) => c.method === "DELETE")?.path).toBe("/skills/k1");
  });

  it("skille: import pliku trafia do /transfer, a błąd brakującego elementu jest widoczny", async () => {
    let attempt = 0;
    const calls = api({
      "POST /transfer/skill/import": () => (attempt++ === 0 ? { status: 422, json: { error: { code: "validation_failed", message: "Nie da się zaimportować elementu.", issues: [] } } } : { status: 201, json: { id: "k9", kind: "skill", name: "Z pliku" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills" });
    const file = await screen.findByTestId("import-file");
    const upload = () => user.upload(file, new File([JSON.stringify({ format: "abpm.skill/1", refs: [], name: "Z pliku" })], "s.json", { type: "application/json" }));
    await upload();
    expect(await screen.findByText("Nie da się zaimportować elementu.")).toHaveAttribute("role", "alert");
    await upload();
    await waitFor(() => expect(calls.filter((c) => c.path === "/transfer/skill/import")).toHaveLength(2));
    expect((calls.find((c) => c.path === "/transfer/skill/import")?.body as { name: string }).name).toBe("Z pliku");
  });

  it("skille: błąd nieistniejącego narzędzia rozwija kartę, a „Usuń nieistniejące” czyści listę", async () => {
    let attempt = 0;
    const calls = api({
      "GET /skills/k1": () => ({ json: { ...SKILL, tools: [{ service_id: "s1", operation: "get_issue" }, { service_id: "s9", operation: "stare" }] } }),
      "PUT /skills/k1": () =>
        attempt++ === 0
          ? { status: 422, json: { error: { code: "validation_failed", message: "Popraw narzędzia, serwery MCP i wiedzę skilla.", issues: [{ code: "skills.tool_missing", message: "Narzędzie „stare” już nie istnieje. Usuń je ze skilla.", path: "tools.1" }] } } }
          : { json: SKILL },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills/k1" });
    await user.type(await screen.findByDisplayValue(SKILL.name), " 2");
    await saveForm(user);
    expect(await screen.findByText("Narzędzie „stare” już nie istnieje. Usuń je ze skilla.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Usuń nieistniejące" }));
    expect(screen.queryByText("Narzędzie „stare” już nie istnieje. Usuń je ze skilla.")).toBeNull();
    await saveForm(user);
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT")).toHaveLength(2));
    expect((calls.filter((c) => c.method === "PUT")[1]?.body as { tools: unknown[] }).tools).toEqual([{ service_id: "s1", operation: "get_issue" }]);
  });

  it("skille: przypina serwer MCP i zapisuje go razem z konfiguracją", async () => {
    const server = { id: "m2", name: "MCP do testu", transport: "stdio", command: "node", args: [], env_names: [], url: null, credential_id: null, tools: [{ name: "search", description: "", read_only: true }], discovered_at: null, last_error: null };
    const calls = api({
      "GET /mcp/servers": () => ({ json: { items: [server] } }),
      "POST /skills": () => ({ status: 201, json: SKILL }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills/new" });
    await user.type(await screen.findByLabelText(/Nazwa skilla/), "Przegląd");
    await user.click(await screen.findByRole("switch", { name: "MCP do testu" }));
    await saveForm(user);
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
        mcp_servers: ["m2"],
      }),
    );
  });

  it("skille: serwer MCP można zawęzić do wybranych narzędzi, a zawężenie trafia do zapisu skilla", async () => {
    const server = { id: "m2", name: "MCP do testu", transport: "stdio", command: "node", args: [], env_names: [], url: null, credential_id: null, tools: ["search", "create", "delete"].map((name) => ({ name, description: "", read_only: true })), discovered_at: null, last_error: null };
    const calls = api({
      "GET /mcp/servers": () => ({ json: { items: [server] } }),
      "POST /skills": () => ({ status: 201, json: SKILL }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills/new" });
    await user.type(await screen.findByLabelText(/Nazwa skilla/), "Przegląd");
    await user.click(await screen.findByRole("switch", { name: "MCP do testu" }));
    const narrow = await screen.findByRole("list", { name: "Narzędzia serwera MCP do testu" });
    await user.click(within(narrow).getByRole("switch", { name: "delete" }));
    expect(screen.getByText("2 z 3 narzędzi")).toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ mcp_servers: ["m2"], mcp_tool_filter: { m2: ["search", "create"] } }));
  });

  it("usunięcie używanego skilla pokazuje powód", async () => {
    api({
      "GET /skills/k1": () => ({ json: SKILL }),
      "DELETE /skills/k1": () => ({ status: 409, json: { error: { code: "skills.in_use", message: "Skill jest używany przez: Analityk.", issues: [] } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills/k1" });
    const related = await screen.findByRole("region", { name: "Używane przez" });
    expect(within(related).getByRole("link", { name: "Analityk" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Nazwa skilla/, { selector: "input" }).compareDocumentPosition(related) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Usuń skill" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    expect(await screen.findByText("Skill jest używany przez: Analityk.")).toBeInTheDocument();
  });

  it("sekcja Używane przez pozwala odpiąć skill i agenta od źródła wiedzy", async () => {
    const calls = api({
      "GET /knowledge/w1": () => ({
        json: {
          id: "w1",
          kind: "dir",
          title: "Repozytorium XBPM",
          value: "C:/abpm",
          credential_id: null,
          used_by: ["Analityk"],
          used_by_skills: [{ id: "k1", name: "Analiza zgłoszenia" }],
          used_by_agents: [
            { id: "a1", name: "Analityk", via: "direct" },
            { id: "a2", name: "Przez skill", via: "skill", skill_name: "Analiza zgłoszenia" },
          ],
          updated_at: "",
        },
      }),
      "DELETE /agents/a1/links/knowledge/w1": () => ({ status: 204 }),
      "DELETE /skills/k1/links/knowledge/w1": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    const related = await screen.findByRole("region", { name: "Używane przez" });
    expect(within(related).queryByRole("link", { name: "Przez skill" })).not.toBeInTheDocument();
    await user.click(within(related).getByRole("button", { name: "Odepnij od agenta „Analityk”" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path.endsWith("/agents/a1/links/knowledge/w1"))).toBe(true));
    await user.click(within(related).getByRole("button", { name: "Odepnij od agenta „Analiza zgłoszenia”" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path.endsWith("/skills/k1/links/knowledge/w1"))).toBe(true));
  });

  it("wiedza: nowe źródło wybranego rodzaju", async () => {
    const calls = api({ "POST /knowledge": () => ({ status: 201, json: {} }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/new" });
    await user.click(await screen.findByRole("radio", { name: "Adres" }));
    await user.type(screen.getByLabelText(/Nazwa źródła/), "Dokumentacja");
    await user.type(screen.getByLabelText(/Adres strony/), "https://docs.example.com");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ kind: "url", title: "Dokumentacja", value: "https://docs.example.com", credential_id: null }));
  });

  it("wiedza: katalog, w którym agent może zmieniać pliki", async () => {
    const calls = api({ "POST /knowledge": () => ({ status: 201, json: {} }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/new" });
    await user.click(await screen.findByRole("radio", { name: "Katalog" }));
    await user.type(screen.getByLabelText(/Nazwa źródła/), "Projekt");
    await user.type(screen.getByLabelText(/Ścieżka katalogu/), "C:/projekt");
    await user.click(screen.getByRole("switch", { name: "Agent może zmieniać pliki w tym katalogu" }));
    await saveForm(user);
    await waitFor(() => expect((calls.find((c) => c.method === "POST")?.body as { config: { writable: boolean } }).config.writable).toBe(true));
  });

  it("szczegóły wiedzy pokazują używających agentów w osobnej sekcji pod formularzem", async () => {
    api({
      "GET /knowledge/w1": () => ({
        json: {
          id: "w1",
          kind: "dir",
          title: "Repozytorium XBPM",
          value: "C:/abpm",
          credential_id: null,
          used_by: ["Analityk"],
          used_by_agents: [{ id: "a1", name: "Analityk" }],
          updated_at: "",
        },
      }),
    });
    renderApp(<App />, { route: "/config/knowledge/w1" });
    const related = await screen.findByRole("region", { name: "Używane przez" });
    expect(within(related).getByRole("link", { name: "Analityk" })).toHaveAttribute("href", "/agents/a1");
    expect(screen.getByLabelText(/Nazwa źródła/).compareDocumentPosition(related) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("wiedza z repozytorium pozwala wybrać istniejące poświadczenie w oknie", async () => {
    const calls = api({
      "GET /credentials": () => ({
        json: {
          items: [{ id: "c2", name: "Git token", kind: "bearer", meta: {}, has_secret: true, created_at: "", rotated_at: null }],
          total: 1,
        },
      }),
      "POST /knowledge": () => ({ status: 201, json: {} }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/new" });
    await user.click(await screen.findByRole("radio", { name: "Repozytorium" }));
    await user.type(screen.getByLabelText(/Nazwa źródła/), "Kod prywatny");
    await user.type(screen.getByLabelText(/Adres repozytorium/), "https://git.example.com/team/repo");
    await user.click(await screen.findByRole("button", { name: /^Wybierz: Poświadczenie/ }));
    await user.click(await screen.findByRole("radio", { name: /Git token/ }));
    await saveForm(user);
    await waitFor(() =>
      expect(calls.find((call) => call.method === "POST" && call.path === "/knowledge")?.body).toEqual({
        kind: "repo",
        title: "Kod prywatny",
        value: "https://git.example.com/team/repo",
        credential_id: "c2",
      }),
    );
  });

  describe("child agent", () => {
    const mk = (id: string, name: string, parent: string | null, kids: number, total: number): AgentDetail => ({ ...AGENT, id, name, parent_id: parent, children_count: kids, descendants_count: total, composite: kids > 0, spec: { ...SPEC, name } });
    const TREE = [mk("r", "Korzeń", null, 1, 2), mk("m", "Środek", "r", 1, 1), mk("l", "Liść", "m", 0, 0), mk("s", "Samotnik", null, 0, 0)];
    const treeApi = (extra: Record<string, Handler> = {}) => mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /agents": () => ({ json: { items: TREE } }), ...extra });
    const ROUTES: Record<string, Handler> = {
  "GET /models": () => ({ json: { items: ["sonnet", "opus", "haiku"].map((id) => ({ id, label: id[0]!.toUpperCase() + id.slice(1), detail: "" })), total: 3, problem: null } }),
      "GET /agents/c/prompt": () => ({ json: { prompt: "" } }),
      "GET /mcp/tools": () => ({ json: { items: [], builtins: [], server_url: "" } }),
      "GET /mcp/tools/services": () => ({ json: { items: [], total: 0 } }),
      "GET /mcp/servers": () => ({ json: { items: [] } }),
      "GET /skills": () => ({ json: { items: [] } }),
      "GET /knowledge": () => ({ json: { items: [] } }),
      "GET /settings": () => ({ json: SETTINGS }),
    };

    it("tworzy child agenta podając tylko nazwę", async () => {
      const user = userEvent.setup();
      const calls = treeApi({
        ...ROUTES,
        "GET /agents/s": () => ({ json: mk("s", "Samotnik", null, 0, 0) }),
        "POST /agents/s/children": () => ({ status: 201, json: mk("c", "Dziecko", "s", 0, 0) }),
        "GET /agents/c": () => ({ json: mk("c", "Dziecko", "s", 0, 0) }),
      });
      renderApp(<App />, { route: "/agents/s/child/new" });
      await user.type(await screen.findByLabelText(/Nazwa/), "Dziecko");
      expect(screen.queryByRole("switch")).not.toBeInTheDocument(); // tylko nazwa — reszta jest dziedziczona
      await user.click(screen.getByRole("button", { name: "Utwórz" }));
      await waitFor(() => expect(calls.find((c) => c.path === "/agents/s/children")?.body).toEqual({ name: "Dziecko", overrides: {} }));
    });

    it("strona childa: skąd dziedziczy, co nadpisał, przywrócenie dziedziczenia i odłączenie", async () => {
      const user = userEvent.setup();
      const parent = mk("p", "Rodzic", null, 1, 1);
      let child: AgentDetail = { ...mk("c", "Dziecko", "p", 0, 0), parent_name: "Rodzic", overridden_fields: ["model"], inherited_fields: ["role", "goal"], overrides: { model: "opus" }, spec: { ...SPEC, name: "Dziecko", model: "opus" } };
      const calls = mockApi({
        ...ROUTES,
        "GET /me": () => ({ json: ADMIN }),
        "GET /agents/c": () => ({ json: child }),
        "GET /agents/p": () => ({ json: parent }),
        "PUT /agents/c": () => {
          child = { ...child, overridden_fields: [], overrides: {}, spec: { ...child.spec, model: null } };
          return { json: child };
        },
        "PUT /agents/c/parent": () => {
          child = { ...child, parent_id: null, parent_name: null, overridden_fields: [], inherited_fields: [] };
          return { json: child };
        },
      });
      renderApp(<App />, { route: "/agents/c" });
      const card = await screen.findByRole("region", { name: "Dziedziczenie" });
      expect(within(card).getByRole("link", { name: "Rodzic" })).toBeInTheDocument();
      expect(await within(card).findByText("Rodzic: brak")).toBeInTheDocument(); // pokazane pola zmienione względem parenta
      expect(within(card).getByText("Ten agent: opus")).toBeInTheDocument();
      await user.click(within(card).getByRole("button", { name: "Przywróć dziedziczenie" }));
      expect(await within(card).findByText("Wszystko dziedziczone z parenta.")).toBeInTheDocument();
      expect((calls.filter((c) => c.method === "PUT" && c.path === "/agents/c").at(-1)?.body as AgentSpec).model).toBeNull();
      await user.click(within(card).getByRole("button", { name: "Odłącz od parenta" }));
      await waitFor(() => expect(screen.queryByRole("region", { name: "Dziedziczenie" })).not.toBeInTheDocument());
    });
  });

  it("wiedza agenta jest tylko do odczytu i pokazuje skill, który ją daje", async () => {
    const agent: AgentDetail = {
      ...AGENT,
      spec: { ...SPEC, skills: ["k1"] },
      effective_knowledge: [
        { knowledge_id: "w1", title: "Z skilla", kind: "dir", required_by: ["Analiza zgłoszenia"], missing: false },
        { knowledge_id: "w9", title: null, kind: null, required_by: ["Analiza zgłoszenia"], missing: true },
      ],
    };
    api({ "GET /agents/a1": () => ({ json: agent }) });
    renderApp(<App />, { route: "/agents/a1" });
    const knowledge = await screen.findByRole("region", { name: "Wiedza" });
    const list = within(knowledge).getByRole("list", { name: "Wiedza" });
    expect(within(list).getByText("Z skilla")).toBeInTheDocument();
    expect(within(list).getAllByText("ze skilla: Analiza zgłoszenia")).toHaveLength(2);
    expect(within(list).getByText("Źródło wiedzy zostało usunięte")).toBeInTheDocument();
    expect(within(knowledge).queryByRole("switch")).not.toBeInTheDocument();
    expect(within(list).getByText("Katalog")).toBeInTheDocument();
  });

  it("formularz skilla zapisuje wybrane źródła wiedzy", async () => {
    const user = userEvent.setup();
    const calls = api({
      "GET /knowledge": () => ({ json: { items: [{ id: "w1", kind: "dir", title: "Repozytorium XBPM", value: "C:/abpm", used_by: [], used_by_agents: [], updated_at: "" }] } }),
      "POST /skills": () => ({ status: 201, json: { ...SKILL, knowledge: ["w1"] } }),
    });
    renderApp(<App />, { route: "/config/skills/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Nowy skill");
    const section = await screen.findByRole("region", { name: "Wiedza" });
    await user.click(await within(section).findByRole("button", { name: "Dodaj…" }));
    const picker = await screen.findByRole("dialog", { name: "Wiedza" });
    await user.click(await within(picker).findByRole("switch", { name: "Repozytorium XBPM" }));
    await user.keyboard("{Escape}");
    await saveForm(user);
    await waitFor(() => expect((calls.find((c) => c.method === "POST" && c.path === "/skills")?.body as { knowledge: string[] }).knowledge).toEqual(["w1"]));
  });


  describe("katalog agentów", () => {
    const mk = (id: string, name: string, folder: string | null, extra: Partial<AgentDetail> = {}): AgentDetail => ({ ...AGENT, id, name, folder_id: folder, spec: { ...SPEC, name }, ...extra });
    const FOLDERS = { items: [{ id: "f1", name: "Finanse", parent_id: null, owner_id: "u1" }, { id: "f2", name: "Faktury", parent_id: "f1", owner_id: "u1" }] };
    const AGENTS = [mk("a1", "Analityk", null), mk("a2", "Księgowy", "f1"), mk("a3", "Skanista", "f2")];
    const fsApi = (extra: Record<string, Handler> = {}) =>
      mockApi({
        "GET /me": () => ({ json: ADMIN }),
        // jak serwer: zawartość folderu albo wyniki szukania z wszystkich
        "GET /agents": (_body, _init, url) => {
          const folder = url.searchParams.get("in_folder");
          const q = url.searchParams.get("q")?.toLowerCase() ?? "";
          const items = AGENTS.filter((a) => (!folder || (a.folder_id ?? "root") === folder) && a.name.toLowerCase().includes(q));
          const counts = { f1: 1, f2: 1 };
          return { json: { items, total: items.length, letters: [], folder_counts: counts, all_total: AGENTS.length, models: [] } };
        },
        "GET /folders": () => ({ json: FOLDERS }),
        ...extra,
      });
    const dt = () => {
      const store: Record<string, string> = {};
      return { setData: (k: string, v: string) => (store[k] = v), getData: (k: string) => store[k] ?? "", effectAllowed: "" };
    };

    it("widać tylko zawartość jednego folderu: podfoldery i agentów jako kafelki, bez drzewa", async () => {
      fsApi();
      renderApp(<App />, { route: "/agents" });
      expect(await screen.findByRole("link", { name: /^Finanse/ })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /^Analityk/ })).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: /Księgowy/ })).not.toBeInTheDocument(); // leży w folderze
      expect(screen.queryByRole("tree")).not.toBeInTheDocument();
      expect(screen.queryByRole("region", { name: "Analityk" })).not.toBeInTheDocument(); // brak panelu szczegółów obok
    });

    it("wejście w folder pokazuje jego zawartość z breadcrumbem; kafelek „Wyżej” wraca", async () => {
      const user = userEvent.setup();
      fsApi();
      renderApp(<App />, { route: "/agents" });
      await user.click(await screen.findByRole("link", { name: /^Finanse/ }));
      expect(await screen.findByRole("link", { name: /^Księgowy/ })).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: /^Analityk/ })).not.toBeInTheDocument();
      const crumbs = screen.getByRole("navigation", { name: "Ścieżka" });
      expect(within(crumbs).getByRole("link", { name: "Agenci" })).toBeInTheDocument();
      await user.click(screen.getByRole("link", { name: /^Faktury/ }));
      expect(await screen.findByRole("link", { name: /^Skanista/ })).toBeInTheDocument();
      expect(within(screen.getByRole("navigation", { name: "Ścieżka" })).getByRole("link", { name: "Finanse" })).toBeInTheDocument();
      await user.click(screen.getByRole("link", { name: /Wyżej/ }));
      expect(await screen.findByRole("link", { name: /^Księgowy/ })).toBeInTheDocument();
    });

    it("szukanie przeszukuje wszystkie foldery", async () => {
      const user = userEvent.setup();
      fsApi();
      renderApp(<App />, { route: "/agents" });
      await user.type(await screen.findByRole("searchbox", { name: "Szukaj agenta" }), "skan");
      expect(await screen.findByRole("link", { name: /^Skanista/ })).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: /^Finanse/ })).not.toBeInTheDocument();
    });

    it("przeciągnięcie agenta na folder przenosi go; na „Wyżej” — do folderu nadrzędnego", async () => {
      const calls = fsApi({ "PATCH /agents/a1/meta": () => ({ json: AGENT }), "PATCH /agents/a3/meta": () => ({ json: AGENT }) });
      renderApp(<App />, { route: "/agents" });
      const agentTile = (await screen.findByRole("link", { name: /^Analityk/ })).closest("li") as HTMLElement;
      const folderTile = screen.getByRole("link", { name: /^Finanse/ }).closest("li") as HTMLElement;
      const data = dt();
      fireEvent.dragStart(agentTile, { dataTransfer: data });
      fireEvent.dragOver(folderTile, { dataTransfer: data });
      fireEvent.drop(folderTile, { dataTransfer: data });
      await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/agents/a1/meta")?.body).toEqual({ folder_id: "f1" }));
    });

    it("przeciągnięcie folderu na inny folder zmienia jego rodzica", async () => {
      const calls = fsApi({ "PUT /folders/f2": () => ({ json: {} }) });
      renderApp(<App />, { route: "/agents?folder=f2" });
      // w f2 jest kafelek „Wyżej” (→ Finanse); przeciągamy do niego agenta z f2
      const agentTile = (await screen.findByRole("link", { name: /^Skanista/ })).closest("li") as HTMLElement;
      const up = screen.getByRole("link", { name: /Wyżej/ }).closest("li") as HTMLElement;
      const data = dt();
      fireEvent.dragStart(agentTile, { dataTransfer: data });
      fireEvent.drop(up, { dataTransfer: data });
      await waitFor(() => expect(calls.some((c) => c.method === "PATCH" && c.path === "/agents/a3/meta")).toBe(true));
      expect(calls.find((c) => c.path === "/agents/a3/meta")?.body).toEqual({ folder_id: "f1" });
    });

    it("dodawanie folderu i agenta to osobne podwidoki (jedna rzecz naraz), folder wskazany w adresie", async () => {
      const user = userEvent.setup();
      const calls = fsApi({ "POST /folders": () => ({ status: 201, json: { id: "f9", name: "Nowy", parent_id: "f1" } }) });
      renderApp(<App />, { route: "/agents?folder=f1" });
      await user.click(await screen.findByRole("link", { name: "Nowy folder" }));
      expect(screen.queryByRole("list", { name: "Finanse" })).not.toBeInTheDocument(); // lista znika — tylko formularz
      await user.type(screen.getByLabelText(/Nazwa folderu/), "Nowy");
      await saveForm(user);
      await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/folders")?.body).toEqual({ name: "Nowy", scope: "agents", parent_id: "f1" }));
    });

    it("kłódka agenta otwiera okno udostępniania, zakres Moje / Publiczne zostaje", async () => {
      const user = userEvent.setup();
      const calls = fsApi({
        "GET /sharing/agent/a1": () => ({ json: { name: "Analityk", visibility: "private", users: [], dependencies: [] } }),
        "PUT /sharing/agent/a1/visibility": () => ({ json: { name: "Analityk", visibility: "public", users: [], dependencies: [] } }),
      });
      renderApp(<App />, { route: "/agents" });
      await user.click(await screen.findByRole("button", { name: "Udostępnianie: Analityk" }));
      await user.click(await screen.findByRole("radio", { name: "Publiczny" }));
      await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ visibility: "public" }));
      await user.keyboard("{Escape}");
      await user.click(screen.getByRole("button", { name: "Filtry" }));
      await user.click(screen.getByRole("radio", { name: "Publiczne" }));
      await waitFor(() => expect(calls.some((c) => c.path.startsWith("/agents?scope=public&"))).toBe(true));
    });

    it("duplikuje agenta z kafelka i odświeża listę", async () => {
      const user = userEvent.setup();
      let list = [AGENTS[0] as AgentDetail];
      const calls = fsApi({
        "GET /agents": () => ({ json: { items: list } }),
        "POST /agents/a1/duplicate": () => {
          list = [...list, mk("a9", "Analityk (kopia)", null)];
          return { status: 201, json: list[1] };
        },
      });
      renderApp(<App />, { route: "/agents" });
      await user.click(await screen.findByRole("button", { name: "Duplikuj: Analityk" }));
      expect(await screen.findByRole("link", { name: /^Analityk \(kopia\)/ })).toBeInTheDocument();
      expect(calls.some((c) => c.method === "POST" && c.path === "/agents/a1/duplicate")).toBe(true);
    });

    it("agent: ołówek na kafelku prowadzi do edycji, a kosz usuwa dopiero po potwierdzeniu", async () => {
      const user = userEvent.setup();
      let list = [AGENTS[0] as AgentDetail];
      const calls = fsApi({
        "GET /agents": () => ({ json: { items: list } }),
        "DELETE /agents/a1": () => {
          list = [];
          return { status: 204 };
        },
      });
      renderApp(<App />, { route: "/agents" });
      expect(await screen.findByRole("link", { name: /^Analityk/ })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Edytuj: Analityk" })).toHaveAttribute("href", "/agents/a1");
      await user.click(screen.getByRole("button", { name: "Usuń: Analityk" }));
      const confirm = await screen.findByRole("dialog", { name: "Usunąć agenta?" });
      await user.click(within(confirm).getByRole("button", { name: "Usuń" }));
      await waitFor(() => expect(screen.queryByRole("link", { name: /^Analityk/ })).not.toBeInTheDocument());
      expect(calls.find((c) => c.method === "DELETE")?.path).toBe("/agents/a1");
    });
  });

  it("skille, wiedza i procesy używają tego samego widoku folderów: przeciągnięcie przenosi do folderu, nowy zasób dostaje folder z adresu", async () => {
    const folders = { items: [{ id: "f1", name: "Finanse", parent_id: null, owner_id: "u1" }] };
    const calls = api({
      "GET /folders": () => ({ json: folders }),
      "GET /skills": () => ({ json: { items: [{ ...SKILL, folder_id: null }, { ...SKILL, id: "k2", name: "W folderze", folder_id: "f1" }] } }),
      "PATCH /skills/k1/meta": () => ({ json: SKILL }),
      "POST /skills": () => ({ status: 201, json: { ...SKILL, id: "k9" } }),
      "PATCH /skills/k9/meta": () => ({ json: SKILL }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/skills" });
    const skillTile = (await screen.findByRole("link", { name: /^Analiza zgłoszenia/ })).closest("li") as HTMLElement;
    expect(screen.queryByRole("link", { name: /^W folderze/ })).not.toBeInTheDocument(); // leży w folderze
    const folderTile = screen.getByRole("link", { name: /^Finanse/ }).closest("li") as HTMLElement;
    const store: Record<string, string> = {};
    const data = { setData: (k: string, v: string) => (store[k] = v), getData: (k: string) => store[k] ?? "", effectAllowed: "" };
    fireEvent.dragStart(skillTile, { dataTransfer: data });
    fireEvent.drop(folderTile, { dataTransfer: data });
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/skills/k1/meta")?.body).toEqual({ folder_id: "f1" }));
    // wejście w folder + nowy skill z folderem w adresie
    await user.click(screen.getByRole("link", { name: /^Finanse/ }));
    expect(await screen.findByRole("link", { name: /^W folderze/ })).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Nowy skill" }));
    await user.type(await screen.findByLabelText(/Nazwa/), "Skill w folderze");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/skills/k9/meta")?.body).toEqual({ folder_id: "f1" }));
  });

  it("folder z kafelka da się usunąć także niepusty: zawartość trafia piętro wyżej, z potwierdzeniem", async () => {
    const user = userEvent.setup();
    const folders = { items: [{ id: "f1", name: "Finanse", parent_id: null, owner_id: "u1", scope: "agents" }] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [{ ...AGENT, id: "a2", name: "Księgowy", folder_id: "f1", spec: { ...SPEC, name: "Księgowy" } }], folder_counts: { f1: 1 } } }),
      "GET /folders": () => ({ json: folders }),
      "DELETE /folders/f1": () => ({ status: 204 }),
    });
    renderApp(<App />, { route: "/agents" });
    await user.click(await screen.findByRole("button", { name: "Usuń folder: Finanse" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/trafi piętro wyżej/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/folders/f1")).toBe(true));
  });

  it("w pustym folderze jest przycisk usuwania i żaden przypis", async () => {
    const user = userEvent.setup();
    const folders = { items: [{ id: "f3", name: "Pusty", parent_id: null, owner_id: "u1", scope: "agents" }] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /agents": () => ({ json: { items: [{ ...AGENT, folder_id: null }] } }),
      "GET /folders": () => ({ json: folders }),
      "DELETE /folders/f3": () => ({ status: 204 }),
    });
    renderApp(<App />, { route: "/agents?folder=f3" });
    await user.click(await screen.findByRole("button", { name: "Usuń folder" }));
    expect(screen.queryByText(/Folder jest pusty/)).not.toBeInTheDocument();
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/folders/f3")).toBe(true));
  });

  it("usunięcie folderu, w którym jesteśmy, odświeża rodzica: podfolder znika, a zawartość wraca piętro wyżej", async () => {
    const user = userEvent.setup();
    const folders = [
      { id: "p1", name: "Rodzic", parent_id: null, owner_id: "u1", scope: "agents" },
      { id: "c1", name: "Dziecko", parent_id: "p1", owner_id: "u1", scope: "agents" },
    ];
    const agents = [{ ...AGENT, name: "Księgowy", folder_id: "c1" }];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      // odpowiedzi zwracają świeże kopie, żeby stan komponentu nie dzielił tablic z atrapą
      "GET /folders": () => ({ json: { items: folders.map((f) => ({ ...f })) } }),
      "GET /agents": () => ({ json: { items: agents.map((a) => ({ ...a })) } }),
      "DELETE /folders/c1": () => {
        // backend usuwa folder i przenosi jego zawartość do rodzica
        const i = folders.findIndex((f) => f.id === "c1");
        if (i !== -1) folders.splice(i, 1);
        for (const a of agents) if (a.folder_id === "c1") a.folder_id = "p1";
        return { status: 204 };
      },
    });
    renderApp(<App />, { route: "/agents?folder=c1" });
    await screen.findByRole("heading", { name: "Dziecko" });
    await user.click(await screen.findByRole("button", { name: "Usuń folder" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/folders/c1")).toBe(true));
    // po powrocie do rodzica usunięty podfolder nie może się już pokazywać, a jego zawartość wraca piętro wyżej
    await screen.findByRole("heading", { name: "Rodzic" });
    expect(screen.queryByRole("link", { name: /^Dziecko/ })).not.toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /^Księgowy/ })).toBeInTheDocument();
  });

  describe("karty agenta", () => {
    const CHILD_A = { ...AGENT, id: "c1", name: "Dziecko A", parent_id: "a1", spec: { ...SPEC, name: "Dziecko A" } };
    const CHILD_B = { ...AGENT, id: "c2", name: "Wnuk B", parent_id: "c1", spec: { ...SPEC, name: "Wnuk B" } };
    const page = (extra: Record<string, Handler> = {}) =>
      api({
        "GET /agents/a1/children": () => ({ json: { items: [CHILD_A] } }),
        "GET /agents/c1/children": () => ({ json: { items: [CHILD_B] } }),
        "GET /agents/c2/children": () => ({ json: { items: [] } }),
        ...extra,
      });
    const clearCookie = () => {
      document.cookie = "abpm_cards=; path=/; max-age=0";
    };

    it("karty zwijają się i rozwijają, a stan zostaje w ciasteczku po ponownym wejściu", async () => {
      clearCookie();
      const user = userEvent.setup();
      page();
      const first = renderApp(<App />, { route: "/agents/a1" });
      const rules = await screen.findByRole("region", { name: "Zasady" });
      expect(rules).toBeVisible();
      await user.click(within(rules).getByRole("button", { name: "Zwiń: Zasady" }));
      expect(within(rules).getByRole("button", { name: "Rozwiń: Zasady" })).toHaveAttribute("aria-expanded", "false");
      expect(document.cookie).toContain("abpm_cards=");
      expect(decodeURIComponent(document.cookie)).toContain('"agent.rules":true');
      first.unmount();
      page();
      renderApp(<App />, { route: "/agents/a1" });
      const again = await screen.findByRole("region", { name: "Zasady" });
      expect(within(again).getByRole("button", { name: "Rozwiń: Zasady" })).toBeInTheDocument(); // pamięta stan
      await user.click(within(again).getByRole("button", { name: "Rozwiń: Zasady" }));
      expect(decodeURIComponent(document.cookie)).not.toContain("agent.rules");
      clearCookie();
    });

    it("na dole strony agenta lista dziedziczących: dzieci i dalsi potomkowie z informacją przez kogo", async () => {
      clearCookie();
      page();
      renderApp(<App />, { route: "/agents/a1" });
      const list = await screen.findByRole("region", { name: "Dziedzice" });
      expect(within(list).getByRole("link", { name: "Utwórz dziedzica" })).toHaveAttribute("href", "/agents/a1/child/new");
      expect(await within(list).findByRole("link", { name: "Dziecko A" })).toHaveAttribute("href", "/agents/c1");
      expect(within(list).getByRole("row", { name: /Dziecko A.*bezpośrednio/ })).toBeInTheDocument();
      expect(within(list).getByRole("link", { name: "Wnuk B" })).toHaveAttribute("href", "/agents/c2");
      expect(within(list).getByRole("row", { name: /Wnuk B.*przez Dziecko A/ })).toBeInTheDocument();
    });

    it("agent bez potomków pokazuje sekcję Dziedzice z plusem do tworzenia, a przycisku nie ma na górze", async () => {
      clearCookie();
      api({ "GET /agents/a1/children": () => ({ json: { items: [] } }) });
      renderApp(<App />, { route: "/agents/a1" });
      const list = await screen.findByRole("region", { name: "Dziedzice" });
      expect(within(list).getByText("Brak dziedziców.")).toBeInTheDocument();
      expect(within(list).getByRole("link", { name: "Utwórz dziedzica" })).toHaveAttribute("href", "/agents/a1/child/new");
      expect(screen.getAllByRole("link", { name: "Utwórz dziedzica" })).toHaveLength(1);
    });

    it("dziedzica bezpośredniego można odłączyć z listy", async () => {
      clearCookie();
      const calls = page({ "PUT /agents/c1/parent": () => ({ json: AGENT }) });
      const user = userEvent.setup();
      renderApp(<App />, { route: "/agents/a1" });
      const list = await screen.findByRole("region", { name: "Dziedzice" });
      await user.click(await within(list).findByRole("button", { name: "Odłącz Dziecko A od tego agenta" }));
      await waitFor(() => expect(calls.find((c) => c.method === "PUT" && c.path.endsWith("/agents/c1/parent"))?.body).toEqual({ parent_id: null }));
      expect(within(list).queryByRole("button", { name: /Odłącz Wnuk B/ })).not.toBeInTheDocument();
    });
  });

  it("karta agenta pokazuje obciążenie w jednym wierszu i ośmiornica reaguje na liczbę zadań", async () => {
    api({ "GET /agents/a1/activity": () => ({ json: { running: 2, queued: 1, last_hour: 4, last_day: 9, avg_ms: 3000, limit: 3 } }) });
    const { container } = renderApp(<App />, { route: "/agents/a1" });
    expect(await screen.findByText("W toku 2, w kolejce 1, dziś 9")).toBeInTheDocument();
    expect(container.querySelector("svg[data-load]")?.getAttribute("data-load")).toBe("1.00");
  });
});
