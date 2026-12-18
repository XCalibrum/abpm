// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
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
    const group = await screen.findByRole("radiogroup", { name: "Pole dla parametru: Zgłaszający" });
    expect(await screen.findByLabelText("Adres formularza")).toHaveValue(`${window.location.origin}/public/form/tok`);
    await user.click(within(group).getByRole("radio", { name: "Imię i nazwisko" }));
    await user.click(screen.getByRole("radio", { name: "Tylko zalogowani" }));
    await user.click(screen.getByRole("radio", { name: "Zwykły" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")?.body as { event_name: string; config: { mapping: unknown; login_required: boolean; process_id: string } };
    expect(body.config).toMatchObject({ process_id: "p1", mapping: { zglaszajacy: "osoba" }, login_required: true, theme: "plain" });
    expect(body.event_name).toBe("");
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
