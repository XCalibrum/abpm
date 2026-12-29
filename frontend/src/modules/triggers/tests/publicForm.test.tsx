// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { formConfig, formState } from "../FormTrigger";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const FORM = {
  name: "Zgłoszenie awarii",
  intro: "Opisz problem.",
  done_message: "Dziękujemy, zajmiemy się tym.",
  needs_login: false,
  login_required: false,
  form: {
    read_only: false,
    sections: [
      {
        title: "",
        columns: 1,
        fields: [
          { key: "osoba", label: "Imię i nazwisko", type: "text", required: true, help: "", options: [] },
          { key: "pilne", label: "Pilne", type: "boolean", required: false, help: "", options: [] },
        ],
      },
    ],
  },
};

describe("Publiczny formularz", () => {
  it("działa bez logowania: wysyła odpowiedź i pokazuje komunikat twórcy", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } }),
      "GET /public-forms/tok": () => ({ json: FORM }),
      "POST /public-forms/tok": () => ({ status: 202, json: { event_id: "e1", duplicate: false } }),
    });
    renderApp(<App />, { route: "/public/form/tok" });
    expect(await screen.findByText("Opisz problem.")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Imię i nazwisko/), "Jan Kowalski");
    await user.click(screen.getByRole("switch", { name: /Pilne/ }));
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    expect(await screen.findByText("Dziękujemy, zajmiemy się tym.")).toBeInTheDocument();
    const sent = calls.find((c) => c.method === "POST" && c.path === "/public-forms/tok");
    expect(sent?.body).toMatchObject({ values: { osoba: "Jan Kowalski", pilne: true } });
    expect(typeof (sent?.body as { submission_id: string }).submission_id).toBe("string");
  });

  it("błąd pola z serwera pojawia się przy polu, a formularz zostaje", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /public-forms/tok": () => ({ json: FORM }),
      "POST /public-forms/tok": () => ({
        status: 422,
        json: { error: { code: "forms.invalid", message: "Formularz zawiera błędy.", issues: [{ path: "values.osoba", message: "Imię i nazwisko: wypełnij to pole." }] } },
      }),
    });
    renderApp(<App />, { route: "/public/form/tok" });
    await user.click(await screen.findByRole("button", { name: "Wyślij" }));
    await waitFor(() => expect(screen.getAllByText(/wypełnij to pole/).length).toBeGreaterThan(0));
    expect(screen.getByRole("button", { name: "Wyślij" })).toBeInTheDocument();
  });

  it("nieznany adres mówi, że formularza nie ma", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    renderApp(<App />, { route: "/public/form/zly" });
    expect(await screen.findByText("Ten formularz nie istnieje albo jest wyłączony.")).toBeInTheDocument();
  });
});

describe("Wyzwalacz Formularz", () => {
  it("autoryzacja API pojawia się przy „Tylko zalogowani” i trzeba ją wybrać", async () => {
    const user = userEvent.setup();
    const service = { id: "f1", name: "Zgłoszenia", kind: "form", event_name: "formularz: Zgłoszenia", enabled: true, config: { channels: "both", form: FORM.form, process_id: "p1" }, last_error: null, processes: [] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/f1": () => ({ json: service }),
      "GET /trigger-services/f1/token": () => ({ json: { hook_path: "/public/form/tok" } }),
      "PUT /trigger-services/f1": () => ({ json: service }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    await screen.findByRole("radio", { name: "Bez logowania" });
    expect(screen.queryByRole("region", { name: "Autoryzacja API" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Tylko zalogowani" }));
    const auth = screen.getByRole("region", { name: "Autoryzacja API" });
    expect(within(auth).queryByRole("radio", { name: "Sam adres" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(await screen.findByText("Przy dostępie tylko dla zalogowanych wybierz autoryzację API.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("zapisuje proces, mapowanie pól na parametry i wymóg logowania", async () => {
    const user = userEvent.setup();
    const service = {
      id: "f1",
      name: "Zgłoszenia",
      kind: "form",
      event_name: "formularz: Zgłoszenia",
      enabled: true,
      config: { form: FORM.form, process_id: "p1", mapping: {}, login_required: false, intro: "", done_message: "" },
      last_error: null,
      processes: [],
    };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/f1": () => ({ json: service }),
      "GET /trigger-services/f1/token": () => ({ json: { hook_path: "/public/form/tok", external: false } }),
      "GET /trigger-services/bridge": () => ({ json: { enabled: false, public_url: null } }),
      "GET /processes/p1": () => ({ json: { id: "p1", name: "Obsługa awarii", spec: { inputs: { sections: [{ title: "", columns: 1, fields: [{ key: "zglaszajacy", label: "Zgłaszający", type: "text", required: true, help: "", options: [] }] }] } } } }),
      "PUT /trigger-services/f1": () => ({ json: service }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    const choose = await screen.findByRole("button", { name: "Wybierz: Pole dla parametru: Zgłaszający" });
    expect(screen.getByRole("table", { name: "Parametry procesu" })).toHaveTextContent("Zgłaszający");
    expect(await screen.findByLabelText("Adres formularza")).toHaveValue(`${window.location.origin}/public/form/tok`);
    await user.click(choose);
    await user.click(await screen.findByRole("radio", { name: "Imię i nazwisko" }));
    await user.click(screen.getByRole("radio", { name: "Tylko zalogowani" }));
    await user.click(screen.getByRole("radio", { name: "Zwykły" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")?.body as { event_name: string; config: { mapping: unknown; login_required: boolean; process_id: string } };
    expect(body.config).toMatchObject({ process_id: "p1", mapping: { zglaszajacy: "osoba" }, login_required: true, theme: "plain" });
    expect(body.event_name).toBe("");
  });

  it("pozwala nadać polu klucz w JSON, a nowe pole dostaje klucz z etykiety", async () => {
    const user = userEvent.setup();
    const service = { id: "f1", name: "Zgłoszenia", kind: "form", event_name: "formularz: Zgłoszenia", enabled: true, config: { channels: "both", form: FORM.form, process_id: "p1", mapping: {} }, last_error: null, processes: [] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/f1": () => ({ json: service }),
      "GET /trigger-services/f1/token": () => ({ json: { hook_path: "/public/form/tok", external: false } }),
      "GET /trigger-services/bridge": () => ({ json: { enabled: false, public_url: null } }),
      "GET /processes/p1": () => ({ json: { id: "p1", name: "Obsługa", spec: {} } }),
      "PUT /trigger-services/f1": () => ({ json: service }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    await user.click((await screen.findAllByRole("button", { name: "Edytuj pole" }))[0]!);
    await user.type(screen.getByLabelText("Klucz w JSON (API)"), "customerName");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")?.body as { config: { json_keys: unknown } };
    expect(body.config.json_keys).toEqual({ osoba: "customerName" });

    const state = formState({ channels: "both", form: { sections: [{ title: "", fields: [{ key: "nowe_pole", label: "Numer NIP", type: "text", required: true, help: "", options: [] }] }] }, mapping: { nip: "nowe_pole" }, json_keys: { nowe_pole: "vatId" } });
    expect(formConfig(state, new Set())).toMatchObject({ mapping: { nip: "numer_nip" }, json_keys: { numer_nip: "vatId" } });
  });

  it("włącza rozmowę z limitem pytań i polem kolejnych pytań", async () => {
    const user = userEvent.setup();
    const opis = { key: "opis", label: "Pytanie", type: "textarea", required: false, help: "", options: [] };
    const form = { ...FORM.form, sections: [{ ...FORM.form.sections[0], fields: [...(FORM.form.sections[0]?.fields ?? []), opis] }] };
    const service = {
      id: "f1",
      name: "Pytania",
      kind: "form",
      event_name: "formularz: Pytania",
      enabled: true,
      config: { form, process_id: "p1", mapping: {}, login_required: false, intro: "", done_message: "" },
      last_error: null,
      processes: [],
    };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /trigger-services/f1": () => ({ json: service }),
      "GET /trigger-services/f1/token": () => ({ json: { hook_path: "/public/form/tok", external: false } }),
      "GET /trigger-services/bridge": () => ({ json: { enabled: false, public_url: null } }),
      "GET /processes/p1": () => ({ json: { id: "p1", name: "Obsługa", spec: { inputs: { sections: [{ title: "", columns: 1, fields: [{ key: "historia", label: "Historia", type: "textarea", required: false, help: "", options: [] }] }] } } } }),
      "PUT /trigger-services/f1": () => ({ json: service }),
    });
    renderApp(<App />, { route: "/config/triggers/f1" });
    await user.click(await screen.findByRole("radio", { name: "Rozmowa z kolejnymi pytaniami" }));
    const limit = screen.getByLabelText(/Limit pytań w rozmowie/);
    await user.clear(limit);
    await user.type(limit, "5");
    const follow = await screen.findByRole("radiogroup", { name: "Pole kolejnych pytań" });
    await user.click(within(follow).getByRole("radio", { name: "Pytanie" }));
    const history = await screen.findByRole("radiogroup", { name: "Parametr procesu na treść rozmowy" });
    await user.click(within(history).getByRole("radio", { name: "Historia" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")?.body as { config: { conversation: unknown } };
    expect(body.config.conversation).toMatchObject({ enabled: true, max_turns: 5, followup_field: "opis", history_param: "historia" });
  });

  it("domyślnie ma wygląd „Morze” z logo i stopką, bez asystenta AI, a „Zwykły” go nie pokazuje", async () => {
    const opis = { key: "opis", label: "Opis", type: "textarea", required: false, help: "", options: [] };
    const withText = { ...FORM, form: { ...FORM.form, sections: [{ ...FORM.form.sections[0], fields: [...(FORM.form.sections[0]?.fields ?? []), opis] }] } };
    mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } }),
      "GET /public-forms/tok": () => ({ json: withText }),
      "GET /public-forms/zwykly": () => ({ json: { ...FORM, theme: "plain" } }),
    });
    const { unmount } = renderApp(<App />, { route: "/public/form/tok" });
    expect(await screen.findByText("Opisz problem.")).toBeInTheDocument();
    expect(screen.getByTestId("pubform-ocean")).toBeInTheDocument();
    expect(screen.getByText("Działa na XBPM")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Asystent AI/ })).not.toBeInTheDocument();
    unmount();
    renderApp(<App />, { route: "/public/form/zwykly" });
    expect(await screen.findByText("Opisz problem.")).toBeInTheDocument();
    expect(screen.queryByTestId("pubform-ocean")).not.toBeInTheDocument();
  });
});

describe("Formularz w trybie rozmowy", () => {
  const opis = { key: "opis", label: "Pytanie", type: "textarea", required: false, help: "", options: [] };
  const CHAT = {
    ...FORM,
    form: { ...FORM.form, sections: [{ ...FORM.form.sections[0], fields: [...(FORM.form.sections[0]?.fields ?? []), opis] }] },
    conversation: { max_turns: 2, followup_field: "opis" },
  };

  it("pokazuje pytanie do odczytu, odpowiedź i kolejne pytanie tylko w polu rozmowy z poprzednim zdarzeniem", async () => {
    const user = userEvent.setup();
    let polls = 0;
    const calls = mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } }),
      "GET /public-forms/tok": () => ({ json: CHAT }),
      "POST /public-forms/tok": () => ({ status: 202, json: { event_id: `e${calls.filter((c) => c.method === "POST").length}`, duplicate: false } }),
      "GET /public-forms/tok/answers/e1": () => ({ json: ++polls < 2 ? { status: "working", answer: "", files: [], turns_left: 1, turn: 1 } : { status: "done", answer: "Paczka jedzie do Ciebie.", files: [{ id: "f1", name: "raport.pdf", size: 10 }], turns_left: 1, turn: 1 } }),
      "GET /public-forms/tok/answers/e2": () => ({ json: { status: "done", answer: "Dojdzie jutro.", files: [], turns_left: 0, turn: 2 } }),
    });
    renderApp(<App />, { route: "/public/form/tok" });
    await user.type(await screen.findByLabelText(/Imię i nazwisko/), "Jan Kowalski");
    await user.type(screen.getByRole("textbox", { name: /Pytanie/ }), "Gdzie jest paczka?");
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    expect(await screen.findByText("Pracuję nad odpowiedzią")).toBeInTheDocument();
    expect(await screen.findByText("Paczka jedzie do Ciebie.", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "raport.pdf" })).toHaveAttribute("href", "/api/public-forms/tok/answers/e1/files/f1");
    // pierwsze pytanie zostaje do odczytu, a pole kolejnego pytania jest puste, bez imienia
    expect(screen.getAllByRole("textbox", { name: /Pytanie/ })).toHaveLength(2);
    expect(screen.getAllByLabelText(/Imię i nazwisko/)).toHaveLength(1);
    await user.type(screen.getAllByRole("textbox", { name: /Pytanie/ })[1] as HTMLElement, "A kiedy dojdzie?");
    expect(screen.getByText("ostatnie pytanie")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wyślij pytanie" }));
    expect(await screen.findByText("Dojdzie jutro.", undefined, { timeout: 5000 })).toBeInTheDocument();
    const second = calls.filter((c) => c.method === "POST" && c.path === "/public-forms/tok")[1];
    expect(second?.body).toMatchObject({ values: { opis: "A kiedy dojdzie?" }, continue_from: "e1" });
    // limit pytań wyczerpany: jest informacja i nowa rozmowa, bez kolejnego pola
    expect(screen.getByText("To była ostatnia odpowiedź w tej rozmowie.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nowa rozmowa" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Wyślij pytanie" })).not.toBeInTheDocument();
  });

  it("gdy sprawę przejmuje człowiek, pokazuje komunikat o kontakcie i nie pozwala pytać dalej", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /me": () => ({ status: 401, json: { error: { code: "auth.required", message: "Zaloguj się.", issues: [] } } }),
      "GET /public-forms/tok": () => ({ json: CHAT }),
      "POST /public-forms/tok": () => ({ status: 202, json: { event_id: "e1", duplicate: false } }),
      "GET /public-forms/tok/answers/e1": () => ({ json: { status: "manual", answer: "", files: [], message: "Zadzwoń: 000 000 000", turns_left: 1, turn: 1 } }),
    });
    renderApp(<App />, { route: "/public/form/tok" });
    await user.type(await screen.findByLabelText(/Imię i nazwisko/), "Jan");
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    expect(await screen.findByText("Zadzwoń: 000 000 000", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Wyślij pytanie" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nowa rozmowa" })).toBeInTheDocument();
  });
});
