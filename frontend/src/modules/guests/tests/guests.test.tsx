// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";

const NO_ACCESS = { people: [] as string[], groups: [] as string[], prefill: {}, objects: [] as string[] };
const GATE = { name: "Rezerwacja", needs_login: false, needs_guest: true, theme: "plain", can_send: true };
const FORM = { name: "Rezerwacja", needs_login: false, theme: "plain", guest: { email: "anna@firma.test", name: "Anna" }, form: { sections: [{ title: "", columns: 1, fields: [{ key: "opis", label: "Opis", type: "text", required: false, help: "", options: [] }] }] } };
const NOBODY = () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } });

beforeEach(() => sessionStorage.clear());

describe("Gość z kodem", () => {
  it("formularz otwiera się po adresie i kodzie, a prośba o kod nie zdradza, kto ma dostęp", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": NOBODY,
      "GET /public-forms/tok": () => ({ json: sessionStorage.getItem("xbpm.guest.tok") ? FORM : GATE }),
      "POST /public-forms/tok/guest/code": () => ({ status: 202, json: { ok: true } }),
      "POST /public-forms/tok/guest/login": () => ({ json: { token: "sesja" } }),
    });
    renderApp(<App />, { route: "/public/form/tok" });
    await user.type(await screen.findByLabelText(/Adres e-mail/), "anna@firma.test");
    await user.click(screen.getByRole("button", { name: "Wyślij mi kod" }));
    expect(await screen.findByText("Jeśli ten adres ma dostęp, wysłaliśmy kod.")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Kod dostępu/), "ABCD-EFGH");
    await user.click(screen.getByRole("button", { name: "Wejdź" }));
    expect(await screen.findByLabelText("Opis")).toBeInTheDocument();
    expect(sessionStorage.getItem("xbpm.guest.tok")).toBe("sesja");
    expect(screen.getByRole("button", { name: "Wyloguj" })).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/public-forms/tok/guest/login")?.body).toEqual({ email: "anna@firma.test", code: "ABCD-EFGH" });
  });

});

describe("Dostęp „Gość z kodem” w usłudze Formularz", () => {
  it("zapisuje się w konfiguracji i daje przejście do listy gości", async () => {
    const user = userEvent.setup();
    const form = FORM.form;
    const service = { id: "f1", name: "Rezerwacja", kind: "form", event_name: "formularz: Rezerwacja", enabled: true, config: { channels: "form", form, process_id: "p1" }, last_error: null, processes: [] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/f1": () => ({ json: service }),
      "GET /trigger-services/f1/token": () => ({ json: { hook_path: "/public/form/tok" } }),
      "PUT /trigger-services/f1": () => ({ json: service }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    await user.click(await screen.findByRole("radio", { name: "Gość z kodem" }));
    expect(within(screen.getByRole("main")).getByRole("link", { name: "Goście" })).toHaveAttribute("href", "/config/triggers/f1/guests");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ config: { access: "guest", login_required: false } }));
  });
});

describe("Przejście do gości przed zapisem", () => {
  it("nie gubi wybranych kanałów i dostępu", async () => {
    const user = userEvent.setup();
    const service = { id: "f1", name: "Rezerwacja", kind: "form", event_name: "formularz: Rezerwacja", enabled: true, config: { channels: "both", form: FORM.form, process_id: "p1" }, last_error: null, processes: [] };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/f1": () => ({ json: service }),
      "GET /trigger-services/f1/token": () => ({ json: { hook_path: "/public/form/tok" } }),
      "GET /guests/trigger/f1": () => ({ json: { items: [], total: 0, access: NO_ACCESS, mail_ready: false } }),
      "POST /guests/trigger/f1/sync": () => ({ json: { added: 0, next: null } }),
      "GET /guest-catalog/people": () => ({ json: { items: [], total: 0 } }),
      "GET /guest-catalog/groups": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    await user.click(await screen.findByRole("radio", { name: "Tylko formularz" }));
    await user.click(screen.getByRole("radio", { name: "Gość z kodem" }));
    await user.click(within(screen.getByRole("main")).getByRole("link", { name: "Goście" }));
    await user.click(await screen.findByRole("link", { name: "Usługa" }));
    await waitFor(() => expect(screen.getByRole("radio", { name: "Gość z kodem" })).toBeChecked());
    expect(screen.getByRole("radio", { name: "Tylko formularz" })).toBeChecked();
  });
});

const ROW = { id: "g1", email: "anna@firma.test", name: "Anna", active: true, code: "ABCD-EFGH", code_expires_at: null, locked_until: null, last_login_at: null, logged_in: false, send_state: "", send_error: "", problem: "" };
const EWA = { ...ROW, id: "g2", email: "ewa@firma.test", name: "Ewa", code: "JKLM-NPQR" };
const GROUP = { id: "gr1", name: "Dostawcy", description: "", kind: "list", count: 2 };

describe("Goście przy usłudze", () => {
  it("wskazuje grupę i wysyła zaproszenia tylko zaznaczonym", async () => {
    const user = userEvent.setup();
    let access = NO_ACCESS;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guests/trigger/s1": () => ({ json: { items: [ROW, EWA], total: 2, access, mail_ready: true, sends: { queued: 0, sent: 0, error: 0 } } }),
      "POST /guests/trigger/s1/sync": () => ({ json: { added: 0, next: null } }),
      "GET /guest-catalog/people": () => ({ json: { items: [], total: 0 } }),
      "GET /guest-catalog/groups": () => ({ json: { items: [GROUP], total: 1 } }),
      "PUT /guests/trigger/s1/access": (body) => {
        access = { ...NO_ACCESS, ...(body as object) };
        return { json: access };
      },
      "POST /guests/trigger/s1/invite": () => ({ status: 202, json: { queued: 1 } }),
    });
    renderApp(<App />, { route: "/config/triggers/s1/guests" });
    expect(await screen.findByText("ABCD-EFGH")).toBeInTheDocument();
    // działającego gościa nie da się usunąć z listy, tylko zablokować
    expect(screen.queryByRole("button", { name: "Usuń z listy: anna@firma.test" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wybierz grupy" }));
    await user.click(await screen.findByRole("switch", { name: /Dostawcy/ }));
    await waitFor(() => expect(calls.find((c) => c.path === "/guests/trigger/s1/access")?.body).toEqual({ people: [], groups: ["gr1"], prefill: {} }));
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Wyślij zaproszenia (0)" })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "Zaznacz: ewa@firma.test" }));
    await user.click(screen.getByRole("button", { name: "Wyślij zaproszenia (1)" }));
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/guests/trigger/s1/invite")?.body).toEqual({ ids: ["g2"] }));
  });

  it("pola formularza wypełnia z rekordu grupy, bez pól poufnych", async () => {
    const user = userEvent.setup();
    const access = { people: [], groups: ["gr2"], prefill: {}, objects: ["o1"] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guests/trigger/s1": () => ({ json: { items: [{ ...ROW, record_id: "r1" }], total: 1, access, mail_ready: false } }),
      "POST /guests/trigger/s1/sync": () => ({ json: { added: 0, next: null } }),
      "GET /guest-catalog/people": () => ({ json: { items: [], total: 0 } }),
      "GET /guest-catalog/groups": () => ({ json: { items: [{ ...GROUP, id: "gr2", name: "Pacjenci", kind: "records", count: null }], total: 1 } }),
      "GET /trigger-services/s1": () => ({ json: { config: { form: FORM.form } } }),
      "GET /objects/o1": () => ({ json: { fields: [{ key: "nazwisko", label: "Nazwisko", type: "text" }, { key: "pesel", label: "PESEL", type: "text", confidential: true }] } }),
      "PUT /guests/trigger/s1/access": () => ({ json: access }),
    });
    renderApp(<App />, { route: "/config/triggers/s1/guests" });
    expect(await screen.findByText("z rekordu")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Wybierz: Pole rekordu dla: Opis" }));
    expect(screen.queryByText("PESEL")).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Nazwisko" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/guests/trigger/s1/access")?.body).toEqual({ people: [], groups: ["gr2"], prefill: { opis: "nazwisko" } }));
  });
});

describe("Konfiguracja, Goście", () => {
  it("jest w menu i pozwala zmienić ważność kodu", async () => {
    const user = userEvent.setup();
    const settings = { code_hours: 24, session_hours: 12, send_after_login: false, code_request: true, mail_ready: false };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guest-catalog/people": () => ({ json: { items: [{ id: "p1", email: "anna@firma.test", name: "Anna", language: "", active: true }], total: 1 } }),
      "GET /guest-catalog/settings": () => ({ json: settings }),
      "PUT /guest-catalog/settings": () => ({ json: settings }),
    });
    renderApp(<App />, { route: "/config/guests" });
    expect(await screen.findByRole("link", { name: /anna@firma.test/ })).toHaveAttribute("href", "/config/guests/people/p1");
    await user.click(screen.getByRole("tab", { name: "Ustawienia" }));
    const hours = await screen.findByLabelText("Kod ważny (godziny)");
    await user.clear(hours);
    await user.type(hours, "48");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ code_hours: 48, session_hours: 12, send_after_login: false, code_request: true }));
  });

  it("grupa z listą dodaje wklejone adresy", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guest-catalog/groups/gr1": () => ({ json: { ...GROUP, source: {}, used_by: [] } }),
      "GET /guest-catalog/groups/gr1/members": () => ({ json: { items: [], total: 0 } }),
      "POST /guest-catalog/people/import": () => ({ json: { added: 1, existing: 0, invalid: [] } }),
    });
    renderApp(<App />, { route: "/config/guests/groups/gr1" });
    await user.type(await screen.findByLabelText(/Adresy e-mail/), "ewa@firma.test");
    await user.click(screen.getByRole("button", { name: "Dodaj" }));
    expect(await screen.findByText(/Dodano: 1/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ text: "ewa@firma.test", language: "pl", group_id: "gr1" });
  });
});

describe("Edycja gościa", () => {
  it("zmienia adres e-mail dopiero po potwierdzeniu", async () => {
    const user = userEvent.setup();
    const person = { id: "p1", email: "anna@firma.test", name: "Anna", language: "", active: true, groups: [], used_by: [] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guest-catalog/people/p1": () => ({ json: person }),
      "PATCH /guest-catalog/people/p1": () => ({ json: person }),
    });
    renderApp(<App />, { route: "/config/guests/people/p1" });
    const email = await screen.findByLabelText("Adres e-mail");
    await user.clear(email);
    await user.type(email, "ewa@firma.test");
    await user.tab();
    const confirm = await screen.findByRole("dialog", { name: "Zmienić adres e-mail?" });
    expect(calls.filter((c) => c.method === "PATCH")).toEqual([]);
    await user.click(within(confirm).getByRole("button", { name: "Zmień adres" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({ email: "ewa@firma.test" }));
  });
});

describe("Wspólny komputer", () => {
  it("po wylogowaniu następny gość widzi tylko swoje pola", async () => {
    const user = userEvent.setup();
    const views: Record<string, object> = { a: { ...FORM, values: { opis: "dane Anny" } }, b: { ...FORM, values: { opis: "dane Ewy" }, guest: { email: "ewa@firma.test", name: "Ewa" } } };
    let next = "a";
    mockApi({
      "GET /me": NOBODY,
      "GET /public-forms/tok": () => ({ json: views[sessionStorage.getItem("xbpm.guest.tok") ?? ""] ?? GATE }),
      "POST /public-forms/tok/guest/login": () => ({ json: { token: next } }),
      "POST /public-forms/tok/guest/logout": () => ({ status: 204, json: null }),
    });
    renderApp(<App />, { route: "/public/form/tok" });
    const enter = async (email: string) => {
      await user.clear(await screen.findByLabelText(/Adres e-mail/));
      await user.type(screen.getByLabelText(/Adres e-mail/), email);
      await user.type(screen.getByLabelText(/Kod dostępu/), "ABCD-EFGH");
      await user.click(screen.getByRole("button", { name: "Wejdź" }));
    };
    await enter("anna@firma.test");
    expect(await screen.findByDisplayValue("dane Anny")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wyloguj" }));
    next = "b";
    await enter("ewa@firma.test");
    expect(await screen.findByDisplayValue("dane Ewy")).toBeInTheDocument();
    expect(screen.queryByDisplayValue("dane Anny")).not.toBeInTheDocument();
  });
});
