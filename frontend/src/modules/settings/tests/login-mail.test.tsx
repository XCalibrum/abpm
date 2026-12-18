// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const PROVIDER = { enabled: true, kind: "ldap", domain: "firma.test", default_role: "executor", url: "ldaps://dc1.firma.test", user_template: "", base_dn: "", issuer: "", client_id: "", ca_cert: "", has_client_secret: false };
const MAIL = { host: "", port: 587, security: "starttls", username: "", from_address: "", from_name: "", app_url: "", ca_cert: "", credential_id: "", credential: null, self_reset: false, can_send: false, can_send_links: false };

describe("Ustawienia logowania", () => {
  it("przy włączonej domenie pozwala uzupełnić OpenID Connect i dopiero potem przełączyć", async () => {
    let provider = PROVIDER;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /settings": () => ({ json: { items: [] } }),
      "GET /auth/provider": () => ({ json: provider }),
      "PUT /auth/provider": (body) => {
        const next = { ...provider, ...(body as Partial<typeof PROVIDER>) };
        if (next.kind === "oidc" && !(next.issuer && next.client_id)) {
          return { status: 422, json: { error: { code: "identity.bad_provider", message: "Podaj adres wystawcy.", issues: [] } } };
        }
        provider = next;
        return { json: provider };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=login" });
    await user.click(await screen.findByRole("radio", { name: "OpenID Connect" }));
    const issuer = await screen.findByLabelText("Adres wystawcy (issuer)");
    expect(screen.queryByText("Podaj adres wystawcy.")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przełącz na OpenID Connect" }));
    expect(await screen.findByText("Podaj adres wystawcy.")).toBeInTheDocument();
    await user.type(issuer, "https://sso.firma.test{Enter}");
    await user.type(screen.getByLabelText("Identyfikator klienta"), "xbpm{Enter}");
    await user.click(screen.getByRole("button", { name: "Przełącz na OpenID Connect" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Przełącz na OpenID Connect" })).not.toBeInTheDocument());
    expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ kind: "oidc" });
    expect(provider.kind).toBe("oidc");
  });

  it("zakładka Poczta zapisuje pola, a zmiana szyfrowania przestawia domyślny port", async () => {
    let mail = MAIL;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /settings": () => ({ json: { items: [] } }),
      "GET /auth/mail": () => ({ json: mail }),
      "PUT /auth/mail": (body) => {
        mail = { ...mail, ...(body as Partial<typeof MAIL>), can_send: true };
        return { json: mail };
      },
      "POST /auth/mail/test": () => ({ status: 204 }),
      "GET /credentials": () => ({ json: { items: [{ id: "c1", name: "Skrzynka firmowa", kind: "oauth2_client_credentials" }], total: 1 } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=mail" });
    await user.type(await screen.findByLabelText("Serwer SMTP"), "smtp.firma.test{Enter}");
    await user.click(screen.getByRole("radio", { name: "SSL/TLS" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ security: "ssl", port: 465 }));
    await user.type(screen.getByLabelText("Adres do testu"), "jan@firma.test");
    await user.click(screen.getByRole("button", { name: "Wyślij wiadomość testową" }));
    expect(await screen.findByText(/Wiadomość wysłana/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Konto skrzynki/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Poświadczenie skrzynki/ }));
    await user.click(await screen.findByRole("radio", { name: /Skrzynka firmowa/ }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ credential_id: "c1" }));
  });
});
