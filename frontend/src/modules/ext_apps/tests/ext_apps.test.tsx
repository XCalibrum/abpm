// SPDX-License-Identifier: LicenseRef-ABPM
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import type { ProcessDetail, ProcessSpec } from "@/modules/process_editor/processApi";
import { setLook } from "@/shared/look";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { leave } from "../ConsentPage";

const AUTH = "client_id=xbpm-desktop&redirect_uri=http%3A%2F%2F127.0.0.1%3A5000%2Fcallback&response_type=code&scope=processes.read+runs.start&state=s1&code_challenge=abc&code_challenge_method=S256";
const INFO = {
  client: { id: "xbpm-desktop", name: "XBPM na pulpicie" },
  scopes: [
    { key: "processes.read", label: "x" },
    { key: "runs.start", label: "y" },
  ],
  user: { username: "ania", display_name: "Anna Nowak" },
  redirect_host: "127.0.0.1:5000",
};

afterEach(() => vi.restoreAllMocks());

describe("Ekran zgody aplikacji", () => {
  it("pokazuje aplikację i zakresy, a Zezwól wraca do aplikacji z kodem", async () => {
    const user = userEvent.setup();
    const go = vi.spyOn(leave, "to").mockImplementation(() => undefined);
    let sent: Record<string, unknown> = {};
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /ext/oauth/request": () => ({ json: INFO }),
      "POST /ext/oauth/authorize": (body) => ((sent = body as Record<string, unknown>), { json: { redirect: "http://127.0.0.1:5000/callback?code=k&state=s1" } }),
    });
    renderApp(<App />, { route: `/oauth/authorize?${AUTH}` });
    expect(await screen.findByRole("heading", { name: "XBPM na pulpicie prosi o dostęp do Twojego konta XBPM" })).toBeInTheDocument();
    expect(screen.getByText("Zalogowano jako Anna Nowak")).toBeInTheDocument();
    expect(screen.getByText("Uruchamiać procesy w Twoim imieniu")).toBeInTheDocument();
    expect(screen.getByText("Po zgodzie wrócisz do: 127.0.0.1:5000")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zezwól" }));
    await waitFor(() => expect(go).toHaveBeenCalledWith("http://127.0.0.1:5000/callback?code=k&state=s1"));
    expect(sent).toMatchObject({ client_id: "xbpm-desktop", code_challenge: "abc", state: "s1", approve: true });
    expect(await screen.findByRole("status")).toHaveTextContent("Wracasz do aplikacji");
  });

  it("w stylu neuro zamiast morza i ośmiornicy z rysunku pokazuje siatkę neuronową", async () => {
    act(() => setLook("neuro"));
    try {
      mockApi({ "GET /me": () => ({ json: ADMIN }), "POST /ext/oauth/request": () => ({ json: INFO }) });
      renderApp(<App />, { route: `/oauth/authorize?${AUTH}` });
      expect(await screen.findByRole("heading", { name: /prosi o dostęp/ })).toBeInTheDocument();
      expect(screen.getByTestId("consent-neuro")).toBeInTheDocument();
    } finally {
      act(() => setLook("sea"));
    }
  });

  it("Odmów wysyła odmowę", async () => {
    const user = userEvent.setup();
    vi.spyOn(leave, "to").mockImplementation(() => undefined);
    let approve: unknown;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /ext/oauth/request": () => ({ json: INFO }),
      "POST /ext/oauth/authorize": (body) => ((approve = (body as { approve: boolean }).approve), { json: { redirect: "http://127.0.0.1:5000/callback?error=access_denied" } }),
    });
    renderApp(<App />, { route: `/oauth/authorize?${AUTH}` });
    await user.click(await screen.findByRole("button", { name: "Odmów" }));
    await waitFor(() => expect(approve).toBe(false));
  });

  it("nieznana aplikacja zostaje z komunikatem, bez przekierowania", async () => {
    const go = vi.spyOn(leave, "to").mockImplementation(() => undefined);
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /ext/oauth/request": () => ({ status: 400, json: { error: { code: "ext.bad_client", message: "Ta aplikacja nie jest dopuszczona w XBPM.", issues: [] } } }),
    });
    renderApp(<App />, { route: `/oauth/authorize?${AUTH}` });
    expect(await screen.findByText("Ta aplikacja nie jest dopuszczona w XBPM.")).toBeInTheDocument();
    expect(go).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Zezwól" })).not.toBeInTheDocument();
  });

  it("błąd, który wolno odesłać aplikacji, przekierowuje od razu", async () => {
    const go = vi.spyOn(leave, "to").mockImplementation(() => undefined);
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /ext/oauth/request": () => ({ json: { redirect: "http://127.0.0.1:5000/callback?error=invalid_scope&state=s1" } }),
    });
    renderApp(<App />, { route: `/oauth/authorize?${AUTH}` });
    await waitFor(() => expect(go).toHaveBeenCalledWith("http://127.0.0.1:5000/callback?error=invalid_scope&state=s1"));
  });
});

describe("Połączone aplikacje", () => {
  it("lista i odebranie dostępu po potwierdzeniu", async () => {
    const user = userEvent.setup();
    let items = [{ id: "g1", client_id: "xbpm-desktop", name: "XBPM na pulpicie", scopes: ["runs.start"], device: "XBPM/1.0", created_at: "2026-12-18T10:00:00Z", last_used_at: null }];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /ext/grants": () => ({ json: { items } }),
      "DELETE /ext/grants/g1": () => ((items = []), { status: 204 }),
    });
    renderApp(<App />, { route: "/account/settings" });
    const card = (await screen.findByText("XBPM na pulpicie")).closest("li") as HTMLElement;
    expect(within(card).getByText(/XBPM\/1\.0/)).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Odbierz dostęp: XBPM na pulpicie" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Odbierz dostęp" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/ext/grants/g1")).toBe(true));
    expect(await screen.findByText("Żadna aplikacja nie ma dostępu do Twojego konta.")).toBeInTheDocument();
  });

  it("kod QR z adresem serwera dla aplikacji w telefonie", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /ext/grants": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/account/settings" });
    expect(screen.queryByRole("img", { name: /Kod QR/ })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Pokaż kod QR dla telefonu" }));
    const code = screen.getByRole("img", { name: `Kod QR z adresem ${window.location.origin}` });
    expect(code.querySelectorAll("rect").length).toBeGreaterThan(50);
    expect(screen.getByText(window.location.origin)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ukryj kod QR" }));
    expect(screen.queryByRole("img", { name: /Kod QR/ })).not.toBeInTheDocument();
  });
});

const SPEC: ProcessSpec = {
  name: "Odpowiedz z wiedzy",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [{ id: "s1", pool: "p1", kind: "task", title: "Odpowiedź", instructions: "", max_rounds: 3 }],
  edges: [],
  start: "s1",
  inputs: { sections: [{ title: "", columns: 1, fields: [{ key: "pytanie", label: "Pytanie", type: "textarea", required: true, help: "", options: [] }] }] },
};

function detail(spec: ProcessSpec): ProcessDetail {
  return { id: "w1", name: spec.name, description: "", pools: [], step_count: 1, ready: true, issue_count: 0, version: 1, published_version: 1, has_unpublished_changes: false, updated_at: "", spec, issues: [] };
}

describe("Dostępny w aplikacjach", () => {
  it("włącza pulpit z parametrem na tekst i wynikiem od razu", async () => {
    const user = userEvent.setup();
    let saved: ProcessSpec | undefined;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /settings": () => ({ json: { items: ["external_api.channels.desktop", "external_api.channels.mail", "external_api.channels.salesforce"].map((key) => ({ key, kind: "bool", value: true, default: true, advanced: false })) } }),
      "GET /processes/w1": () => ({ json: detail(SPEC) }),
      "PUT /processes/w1": (body) => ((saved = body as ProcessSpec), { json: detail(saved) }),
    });
    renderApp(<App />, { route: "/processes/w1/channels" });
    await user.click(await screen.findByRole("switch", { name: "Dostępny: Ośmiornica na pulpicie" }));
    await user.click(screen.getByRole("radio", { name: "Pytanie" }));
    await user.click(screen.getByRole("switch", { name: "Pokaż wynik od razu w aplikacji" }));
    expect(screen.queryByRole("radiogroup", { name: "Temat trafia do" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: "Dostępny: Poczta (Outlook, Gmail)" }));
    expect(screen.getByRole("radiogroup", { name: "Temat trafia do" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved).toBeDefined());
    expect(saved?.channels).toEqual([
      { kind: "desktop", input_key: "pytanie", mail: { subject: "", body: "", sender: "", attachments: "" }, show_result: true },
      { kind: "mail", input_key: "", mail: { subject: "", body: "", sender: "", attachments: "" }, show_result: false },
    ]);
  });
});

describe("Ustawienia: aplikacje zewnętrzne", () => {
  it("po włączeniu pokazuje adresy powrotu i zapisuje je", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const user = userEvent.setup();
    const values: Record<string, unknown> = { "external_api.enabled": false };
    const item = (key: string) => ({ key, kind: "text", default: "", advanced: false, value: values[key] ?? "", updated_at: null, updated_by: null });
    const keys = ["external_api.enabled", "external_api.web_url", "external_api.cors_origins", "external_api.channels.mail", "external_api.redirects.xbpm-outlook", "external_api.redirects.xbpm-gmail", "external_api.redirects.xbpm-salesforce"];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /health": () => ({ json: { status: "ok", version: "1", checks: {} } }),
      "GET /settings": () => ({ json: { items: keys.map(item) } }),
      "PUT /settings/external_api.enabled": (body) => ((values["external_api.enabled"] = (body as { value: unknown }).value), { json: item("external_api.enabled") }),
      "PUT /settings/external_api.channels.mail": (body) => ((values["external_api.channels.mail"] = (body as { value: unknown }).value), { json: item("external_api.channels.mail") }),
      "PUT /settings/external_api.redirects.xbpm-outlook": (body) => ((values["external_api.redirects.xbpm-outlook"] = (body as { value: unknown }).value), { json: item("external_api.redirects.xbpm-outlook") }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    expect(screen.queryByRole("textbox", { name: "Adresy powrotu: Outlook" })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("switch", { name: "Włącz API dla aplikacji" }));
    expect(screen.queryByRole("textbox", { name: "Adresy powrotu: Outlook" })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("switch", { name: "Włącz: Poczta (Outlook, Gmail)" }));
    const outlook = await screen.findByRole("textbox", { name: "Adresy powrotu: Outlook" });
    await user.type(outlook, "https://addin.example.com/auth");
    await user.tab();
    await waitFor(() => expect(calls.find((c) => c.path === "/settings/external_api.redirects.xbpm-outlook")?.body).toEqual({ value: "https://addin.example.com/auth" }));
  });

  it("telefon ma własne funkcje z powiadomieniami push i bez adresów powrotu", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const user = userEvent.setup();
    const values: Record<string, unknown> = { "external_api.enabled": true, "external_api.channels.mobile": true };
    const item = (key: string) => ({ key, kind: "bool", default: false, advanced: false, value: values[key] ?? false, updated_at: null, updated_by: null });
    const keys = ["external_api.enabled", "external_api.channels.mobile", "external_api.mobile.tasks", "external_api.mobile.files", "external_api.mobile.agents", "external_api.mobile.push"];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /health": () => ({ json: { status: "ok", version: "1", checks: {} } }),
      "GET /settings": () => ({ json: { items: keys.map(item) } }),
      "PUT /settings/external_api.mobile.push": (body) => ((values["external_api.mobile.push"] = (body as { value: unknown }).value), { json: item("external_api.mobile.push") }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    expect(await screen.findByRole("switch", { name: "Włącz: Telefon (iPhone, Android)" })).toBeChecked();
    expect(screen.getByRole("switch", { name: "Rozmowy z agentami" })).not.toBeChecked();
    expect(screen.getByRole("switch", { name: "Zdjęcia i pliki w poleceniu" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /Adresy powrotu/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: "Powiadomienia push" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/settings/external_api.mobile.push")?.body).toEqual({ value: true }));
  });
});
