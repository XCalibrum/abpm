// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation, useNavigate } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { UserItem } from "../usersApi";

const WORKER: UserItem = { id: "u2", username: "wykonawca", display_name: "Wykonawca", is_active: true, locked: false, has_password: true, roles: ["executor"], permissions: ["agent.run", "process.run", "task.work"], custom_permissions: false };
const GROUPS = [
  { group: "system", permissions: ["agent.run", "process.run", "task.work"] },
  { group: "configuration", permissions: ["agent.manage", "skill.manage", "process.manage", "object.manage"] },
];

const ROLE_OPTIONS = ["executor", "skill_author", "process_author", "agent_author", "configurator", "auditor", "administrator"].map((id) => ({ id, name: "", builtin: true }));

function api(extra: Record<string, Handler> = {}) {
  let current = WORKER;
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /users": () => ({ json: { items: [{ ...ADMIN, display_name: "Administrator", is_active: true, locked: false, has_password: true, roles: ["administrator"], permissions: ["*"], custom_permissions: false }, current] } }),
    "GET /users/u2": () => ({ json: current }),
    "GET /permissions": () => ({ json: { groups: GROUPS } }),
    "GET /role-options": () => ({ json: { items: ROLE_OPTIONS, total: ROLE_OPTIONS.length } }),
    "PATCH /users/u2": (body) => {
      const { sync_role, ...b } = body as Partial<UserItem> & { sync_role?: boolean };
      current = { ...current, ...b, custom_permissions: sync_role === undefined ? !!b.permissions || current.custom_permissions : !sync_role };
      return { json: current };
    },
    ...extra,
  });
}

describe("Użytkownicy", () => {
  it("menu pokazuje pozycję Użytkownicy tylko z uprawnieniem user.manage", async () => {
    api();
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByRole("link", { name: "Użytkownicy i grupy" })).toBeInTheDocument();
  });

  it("wykonawca nie widzi konfiguracji ani monitoringu w menu, tylko zadania", async () => {
    mockApi({ "GET /me": () => ({ json: { ...ADMIN, permissions: ["task.work", "process.run"] } }) });
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByRole("link", { name: /Zadania/ })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("link", { name: "Użytkownicy" })).not.toBeInTheDocument());
    expect(screen.queryByRole("link", { name: "Agenci" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Ustawienia" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Przebiegi/ })).not.toBeInTheDocument();
  });

  it("lista pokazuje kafelki z rolą i statusem", async () => {
    api();
    renderApp(<App />, { route: "/config/users" });
    const list = await screen.findByRole("list", { name: "Użytkownicy" });
    expect(within(list).getByText("Wykonawca", { selector: "span.font-medium" })).toBeInTheDocument();
    expect(within(list).getAllByText("Aktywne")).toHaveLength(2);
  });

  it("strona konta: szablon roli i przełączniki uprawnień zapisują się od razu", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/users/u2" });
    const create = await screen.findByRole("region", { name: "Konfiguracja" });
    const toggle = within(create).getByRole("switch", { name: "Agenci: tworzenie" });
    expect(toggle).toBeDisabled();
    await user.click(screen.getByRole("switch", { name: "Synchronizuj z rolą" }));
    await waitFor(() => expect(toggle).toBeEnabled());
    expect(calls.filter((c) => c.method === "PATCH").at(-1)?.body).toEqual({ sync_role: false });
    await user.click(toggle);
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH").at(-1)?.body).toEqual({ permissions: ["agent.run", "process.run", "task.work", "agent.manage"] }));
    await user.click(screen.getByRole("button", { name: "Wybierz: Rola" }));
    await user.click(await within(await screen.findByRole("dialog", { name: "Rola" })).findByRole("radio", { name: "Konfigurator" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH").at(-1)?.body).toEqual({ roles: ["configurator"] }));
  });

  it("reset hasła pokazuje hasło tymczasowe raz", async () => {
    api({ "POST /users/u2/reset-password": () => ({ json: { temporary_password: "Tmp-Haslo-1234" } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/users/u2" });
    await user.click(await screen.findByRole("button", { name: "Resetuj hasło" }));
    expect(await screen.findByTestId("temp-password")).toHaveTextContent("Tmp-Haslo-1234");
  });

  it("nowe konto: POST z rolą i przejście na stronę konta z hasłem tymczasowym", async () => {
    const calls = api({ "POST /users": () => ({ status: 201, json: { ...WORKER, temporary_password: "Tmp-Nowe-5678" } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/users/new" });
    await user.type(await screen.findByLabelText(/Login/), "nowy");
    await user.click(await screen.findByRole("button", { name: "Wybierz: Rola" }));
    await user.click(await within(await screen.findByRole("dialog", { name: "Rola" })).findByRole("radio", { name: "Autor agentów" }));
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ username: "nowy", display_name: "", roles: ["agent_author"] }));
    expect(await screen.findByTestId("temp-password")).toHaveTextContent("Tmp-Nowe-5678");
  });
});

describe("Logowanie", () => {
  it("brak sesji pokazuje formularz logowania, a poprawne dane wpuszczają do aplikacji", async () => {
    let logged = false;
    const calls = mockApi({
      "GET /me": () => (logged ? { json: ADMIN } : { status: 401, json: { error: { code: "auth.required", message: "Zaloguj się, aby kontynuować.", issues: [] } } }),
      "POST /auth/login": () => {
        logged = true;
        return { json: { ...ADMIN, auth_enabled: true } };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/tasks" });
    await user.type(await screen.findByLabelText(/Login/), "admin");
    await user.type(screen.getByLabelText(/Hasło/), "Atrapa-Testowa#1x9");
    await user.click(screen.getByRole("button", { name: "Zaloguj" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/auth/login")?.body).toEqual({ username: "admin", password: "Atrapa-Testowa#1x9" }));
    expect(await screen.findByRole("link", { name: /Zadania/ })).toBeInTheDocument();
  });

  it("błędne dane pokazują komunikat z serwera i zostają na logowaniu", async () => {
    mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się, aby kontynuować.", issues: [] } } }),
      "POST /auth/login": () => ({ status: 401, json: { error: { code: "auth.required", message: "Nieprawidłowy login lub hasło.", issues: [] } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/tasks" });
    await user.type(await screen.findByLabelText(/Login/), "admin");
    await user.type(screen.getByLabelText(/Hasło/), "zle");
    await user.click(screen.getByRole("button", { name: "Zaloguj" }));
    expect(await screen.findByText("Nieprawidłowy login lub hasło.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zaloguj" })).toBeInTheDocument();
  });
});

/** Atrapa przycisku „Wstecz” przeglądarki i podgląd bieżącej ścieżki. */
function BackProbe() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  return (
    <>
      <output data-testid="path">{pathname}</output>
      <button type="button" onClick={() => navigate(-1)}>
        wstecz-przegladarki
      </button>
    </>
  );
}

describe("Nawigacja Wstecz", () => {
  it("po zapisaniu nowego konta Wstecz prowadzi na listę, a nie z powrotem do wypełnionego formularza", async () => {
    api({ "POST /users": () => ({ status: 201, json: { ...WORKER, temporary_password: "Tmp-1" } }) });
    const user = userEvent.setup();
    renderApp(
      <>
        <App />
        <BackProbe />
      </>,
      { route: "/config/users" },
    );
    await user.click(await screen.findByRole("link", { name: "Nowy użytkownik" }));
    expect(screen.getByTestId("path")).toHaveTextContent("/config/users/new");
    await user.type(await screen.findByLabelText(/Login/), "nowy");
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(screen.getByTestId("path")).toHaveTextContent("/config/users/u2"));
    await user.click(screen.getByRole("button", { name: "wstecz-przegladarki" }));
    await waitFor(() => expect(screen.getByTestId("path")).toHaveTextContent(/^\/config\/users$/));
  });

  it("Anuluj w formularzu nie dokłada wpisu do historii", async () => {
    api();
    const user = userEvent.setup();
    renderApp(
      <>
        <App />
        <BackProbe />
      </>,
      { route: "/config/users" },
    );
    await user.click(await screen.findByRole("link", { name: "Nowy użytkownik" }));
    await user.click(await screen.findByRole("link", { name: "Anuluj" }));
    await waitFor(() => expect(screen.getByTestId("path")).toHaveTextContent(/^\/config\/users$/));
    await user.click(screen.getByRole("button", { name: "wstecz-przegladarki" }));
    // po Anuluj bylo „replace”, więc Wstecz opuszcza listę (tu: początek historii testu), a nie wraca do formularza
    expect(screen.getByTestId("path")).not.toHaveTextContent("/config/users/new");
  });

  it("sekcja dostępu pokazuje elementy z powodem dostępu, szukaniem i stronami", async () => {
    const calls = api({
      "GET /sharing/access/agent": () => ({ json: { items: [{ kind: "agent", id: "a1", name: "Analityk", visibility: "private", via: ["group"], groups: ["Zespół"] }], total: 30 } }),
    });
    renderApp(<App />, { route: "/config/users/u2" });
    expect(await screen.findByText("Analityk")).toBeInTheDocument();
    expect(screen.getByText("Grupa: Zespół")).toBeInTheDocument();
    const url = calls.find((c) => c.path.startsWith("/sharing/access/agent"))?.path ?? "";
    expect(url).toContain("user_id=u2");
    expect(url).toContain("include_public=false");
    expect(screen.queryByRole("checkbox", { name: /Analityk/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /następn/i })).toBeInTheDocument();
  });
});

describe("Role", () => {
  const ROLE = { role: "r1", name: "Magazyn", description: "Stany", permissions: ["task.work"], builtin: false, changed: false, locked: false, deletable: true, users: 2 };

  it("zakładka pokazuje role, a nowa rola idzie z wybranymi uprawnieniami", async () => {
    const calls = api({ "GET /roles": () => ({ json: { items: [ROLE] } }), "POST /roles": () => ({ status: 201, json: ROLE }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/users?tab=roles" });
    const list = await screen.findByRole("list", { name: "Role" });
    expect(within(list).getByText("Magazyn")).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Dodaj rolę" }));
    await user.type(await screen.findByLabelText(/Nazwa roli/), "Kadry");
    await user.click(within(await screen.findByRole("region", { name: "Konfiguracja" })).getByRole("switch", { name: "Agenci: tworzenie" }));
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Kadry", description: "", permissions: ["agent.manage"] }));
  });

  it("strona roli: przełącznik zapisuje od razu, usunięcie po potwierdzeniu", async () => {
    const calls = api({
      "GET /roles/r1": () => ({ json: ROLE }),
      "PATCH /roles/r1": (body) => ({ json: { ...ROLE, ...(body as object) } }),
      "DELETE /roles/r1": () => ({ status: 204 }),
      "GET /roles": () => ({ json: { items: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/users/roles/r1" });
    await user.click(within(await screen.findByRole("region", { name: "Konfiguracja" })).getByRole("switch", { name: "Agenci: tworzenie" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ permissions: ["task.work", "agent.manage"] }));
    await user.click(screen.getByRole("button", { name: "Usuń rolę" }));
    const dialog = await screen.findByRole("alertdialog").catch(() => screen.findByRole("dialog"));
    expect(dialog).toHaveTextContent("2");
    await user.click(within(dialog).getByRole("button", { name: "Usuń rolę" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });
});
