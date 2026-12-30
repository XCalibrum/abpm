// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { isTrackedSave } from "@/shared/saveStatus";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import type { MailDesignData } from "../MailDesignCards";

const DATA: MailDesignData = {
  design: { logo_id: "", header_id: "", color: "#2563eb", footer: "", agent_frame: false, templates: {} },
  default_color: "#2563eb",
  company_logo_id: "",
  main_language: "pl",
  templates: [
    { key: "welcome", variables: ["nazwa", "login", "link", "ważny do"], required: ["link"], defaults: { pl: { subject: "Witaj w XBPM", body: "{link}" }, en: { subject: "Welcome", body: "{link}" } } },
    { key: "password", variables: ["nazwa", "login", "link", "ważny do"], required: ["link"], defaults: { pl: { subject: "XBPM: ustaw hasło", body: "Cześć {nazwa}\n\n{link}" }, en: { subject: "Set your password", body: "{link}" } } },
    { key: "guest_code", variables: ["nazwa", "usługa", "kod", "link", "ważny do"], required: ["kod"], defaults: { pl: { subject: "Twój kod", body: "{kod}" }, en: { subject: "Your code", body: "{code}" } } },
  ],
};

function routes(state: { data: MailDesignData }) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /settings": () => ({ json: { items: [] } }),
    "GET /auth/mail/design": () => ({ json: state.data }),
    "PUT /auth/mail/design": (body) => {
      const change = body as { templates?: Record<string, Record<string, string>> } & Partial<MailDesignData["design"]>;
      const templates = change.templates ? Object.fromEntries(Object.entries(change.templates).map(([k, v]) => [k, Object.fromEntries(Object.entries(v).filter(([, x]) => x))])) : state.data.design.templates;
      state.data = { ...state.data, design: { ...state.data.design, ...change, templates } };
      return { json: state.data };
    },
    "POST /auth/mail/design/preview": (body) => ({ json: { subject: `Podgląd ${(body as { template: string }).template}`, html: "<p>x</p>", text: "x" } }),
    "POST /auth/mail/design/test": () => ({ status: 204 }),
  });
}

describe("Wygląd wiadomości", () => {
  it("zapisuje własny temat, przywraca gotowy i wysyła próbę", async () => {
    const calls = routes({ data: DATA });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=mail&mail=templates" });
    await user.click(await screen.findByRole("button", { name: /Reset hasła/ }));
    const templates = await screen.findByRole("region", { name: "Tekst wiadomości" });
    const subject = within(templates).getByLabelText("Temat");
    expect(subject).toHaveValue("XBPM: ustaw hasło");
    await user.clear(subject);
    await user.type(subject, "Witaj{Enter}");
    subject.blur();
    const puts = () => calls.filter((c) => c.method === "PUT").map((c) => c.body);
    await waitFor(() => expect(puts().at(-1)).toEqual({ templates: { password: { subject: "Witaj" } } }));
    await user.click(await within(templates).findByRole("button", { name: "Przywróć tekst gotowy" }));
    await waitFor(() => expect(puts().at(-1)).toEqual({ templates: { password: { subject: "", body: "" } } }));
    expect(within(templates).getByRole("button", { name: "{ważny do}" })).toBeInTheDocument();

    const preview = screen.getByRole("region", { name: "Podgląd" });
    expect(await within(preview).findByText("Podgląd password")).toBeInTheDocument();
    await user.click(within(preview).getByRole("radio", { name: "Ciemny" }));
    await waitFor(() => expect(calls.filter((c) => c.path === "/auth/mail/design/preview").at(-1)?.body).toEqual({ template: "password", locale: "pl", theme: "dark" }));
    await user.type(within(preview).getByLabelText("Adres do próby"), "jan@firma.test");
    await user.click(within(preview).getByRole("button", { name: "Wyślij próbę" }));
    expect(await within(preview).findByText(/Próba wysłana/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/auth/mail/design/test")?.body).toEqual({ template: "password", locale: "pl", to: "jan@firma.test" });
  });

  it("podgląd i próba to nie zapis, więc nie ma po nich „Zapisane”", () => {
    expect(isTrackedSave("POST", "/auth/mail/design/preview")).toBe(false);
    expect(isTrackedSave("POST", "/auth/mail/design/test")).toBe(false);
    expect(isTrackedSave("PUT", "/auth/mail/design")).toBe(true);
  });

  it("przywrócenie gotowego tekstu usuwa też odrzucony szkic z edytora", async () => {
    const state: { data: MailDesignData } = { data: { ...DATA, design: { ...DATA.design, templates: { password: { subject: "Własny" } } } } };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /settings": () => ({ json: { items: [] } }),
      "GET /auth/mail/design": () => ({ json: state.data }),
      "PUT /auth/mail/design": (body) => {
        const texts = (body as { templates: { password: { subject?: string; body?: string } } }).templates.password;
        if (texts.body) return { status: 422, json: { error: { code: "mail.template", message: "W treści brakuje wstawki {link}." } } };
        state.data = { ...DATA };
        return { json: state.data };
      },
      "POST /auth/mail/design/preview": () => ({ json: { subject: "x", html: "<p>x</p>", text: "x" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=mail&mail=templates&template=password" });
    const templates = await screen.findByRole("region", { name: "Tekst wiadomości" });
    const body = within(templates).getByRole("textbox", { name: "Treść" });
    await user.type(body, " szkic");
    body.blur();
    expect(await within(document.body).findAllByText(/brakuje wstawki/)).not.toHaveLength(0);
    await user.click(within(templates).getByRole("button", { name: "Przywróć tekst gotowy" }));
    await waitFor(() => expect(within(templates).getByRole("textbox", { name: "Treść" })).not.toHaveTextContent("szkic"));
  });

  it("stopkę z odnośnikiem da się poprawić w trybie tekstu i wstawić do treści", async () => {
    const calls = routes({ data: { ...DATA, design: { ...DATA.design, footer: "[Strona](https://firma.test)" } } });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=mail" });
    const look = await screen.findByRole("region", { name: "Wygląd wiadomości" });
    const footer = within(look).getByRole("textbox", { name: "Stopka" });
    await user.type(footer, " Firma");
    footer.blur();
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ footer: "[Strona](https://firma.test) Firma" }));
  });

  it("lista szablonów dzieli je na użytkowników i gości i zaznacza własny tekst", async () => {
    routes({ data: { ...DATA, design: { ...DATA.design, templates: { guest_code: { subject: "Kod" } } } } });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=mail" });
    await user.click(await screen.findByRole("radio", { name: "Szablony" }));
    const users = await screen.findByRole("region", { name: "Użytkownicy" });
    expect(within(users).getAllByRole("button", { name: /Powitanie użytkownika|Reset hasła/ })).toHaveLength(2);
    const guests = screen.getByRole("region", { name: "Goście" });
    expect(within(guests).getByRole("button", { name: /Kod jednorazowy/ })).toHaveTextContent("własny tekst");
    await user.click(within(guests).getByRole("button", { name: /Powitanie gościa/ }));
    expect(await screen.findByRole("heading", { name: "Powitanie gościa" })).toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: /ścieżka|okruszki|breadcrumb/i })).getByRole("link", { name: "Szablony" })).toHaveAttribute("href", "/settings?tab=mail&mail=templates");
  });

  it("zapisuje kolor i przełącznik dla wiadomości agentów", async () => {
    const calls = routes({ data: DATA });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=mail" });
    const look = await screen.findByRole("region", { name: "Wygląd wiadomości" });
    const color = within(look).getByLabelText("Kolor");
    await user.clear(color);
    await user.type(color, "#aa0000{Enter}");
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ color: "#aa0000" }));
    await user.click(within(look).getByRole("switch", { name: /od agentów/ }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ agent_frame: true }));
  });
});
