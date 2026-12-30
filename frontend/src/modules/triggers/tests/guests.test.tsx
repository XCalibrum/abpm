// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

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

  it("lista gości pokazuje kod i dodaje wklejone adresy", async () => {
    const user = userEvent.setup();
    const guest = { id: "g1", email: "anna@firma.test", name: "Anna", active: true, code: "ABCD-EFGH", code_expires_at: "2027-01-01T10:00:00Z", locked_until: null, last_login_at: null, logged_in: false, send_state: "", send_error: "" };
    const config = { code_hours: 24, session_hours: 12, send_after_login: false, code_request: true };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guests/trigger/s1": () => ({ json: { items: [guest], total: 1, config, mail_ready: false } }),
      "POST /guests/trigger/s1/import": () => ({ json: { added: 1, existing: 0, invalid: [] } }),
      "PUT /guests/trigger/s1/settings": () => ({ json: config }),
    });
    renderApp(<App />, { route: "/config/triggers/s1/guests" });
    expect(await screen.findByText("ABCD-EFGH")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Wyślij kod: anna@firma.test" })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Adresy e-mail/), "ewa@firma.test");
    await user.click(screen.getByRole("button", { name: "Dodaj" }));
    expect(await screen.findByText(/Dodano: 1/)).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: /Wyślij mi kod/ }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ ...config, code_request: false }));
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
    expect(screen.getByRole("link", { name: "Goście" })).toHaveAttribute("href", "/config/triggers/f1/guests");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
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
      "GET /guests/trigger/f1": () => ({ json: { items: [], total: 0, config: { code_hours: 24, session_hours: 12, send_after_login: false, code_request: true }, mail_ready: false } }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    await user.click(await screen.findByRole("radio", { name: "Tylko formularz" }));
    await user.click(screen.getByRole("radio", { name: "Gość z kodem" }));
    await user.click(screen.getByRole("link", { name: "Goście" }));
    await user.click(await screen.findByRole("link", { name: "Usługa" }));
    await waitFor(() => expect(screen.getByRole("radio", { name: "Gość z kodem" })).toBeChecked());
    expect(screen.getByRole("radio", { name: "Tylko formularz" })).toBeChecked();
  });
});

describe("Goście z rekordów", () => {
  it("wskazuje pola obiektu, zapisuje źródło, wczytuje rekordy i zaprasza wszystkich", async () => {
    const user = userEvent.setup();
    const config = { code_hours: 24, session_hours: 12, send_after_login: false, code_request: true, object_id: "o1", email_field: "", name_field: "", language_field: "", filters: { op: "and", items: [] }, prefill: {} };
    const guest = { id: "g1", email: "anna@firma.test", name: "Anna", active: true, code: "ABCD-EFGH", code_expires_at: null, locked_until: null, last_login_at: null, logged_in: false, send_state: "", send_error: "", record_id: "r1", problem: "" };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guests/trigger/s1": () => ({ json: { items: [guest], total: 1, config, mail_ready: true, sends: { queued: 0, sent: 0, error: 0 } } }),
      "GET /trigger-services/s1": () => ({ json: { config: { form: FORM.form } } }),
      "GET /objects/o1": () => ({ json: { name: "Pacjent", fields: [{ key: "poczta", label: "Poczta", type: "text" }, { key: "nazwisko", label: "Nazwisko", type: "text" }, { key: "pesel", label: "PESEL", type: "text", confidential: true }] } }),
      "POST /guests/trigger/s1/sync": () => ({ json: { added: 0, next: null } }),
      "PUT /guests/trigger/s1/settings": () => ({ json: config }),
      "POST /guests/trigger/s1/invite": () => ({ status: 202, json: { queued: 1 } }),
    });
    renderApp(<App />, { route: "/config/triggers/s1/guests" });
    expect(await screen.findByText("z rekordu")).toBeInTheDocument();
    // działającego rekordu nie da się usunąć, tylko wyłączyć
    expect(screen.queryByRole("button", { name: "Usuń: anna@firma.test" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zapisz źródło gości" })).toBeDisabled();
    await user.click(await screen.findByRole("button", { name: "Wybierz: Pole z adresem e-mail" }));
    expect(screen.queryByText("PESEL")).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Poczta" }));
    await user.click(screen.getByRole("button", { name: "Wybierz: Pole rekordu dla: Opis" }));
    await user.click(screen.getByRole("radio", { name: "Nazwisko" }));
    await user.click(screen.getByRole("button", { name: "Zapisz źródło gości" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ object_id: "o1", email_field: "poczta", prefill: { opis: "nazwisko" } }));
    await user.click(screen.getByRole("button", { name: "Wyślij zaproszenia" }));
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/guests/trigger/s1/invite")).toBe(true));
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
