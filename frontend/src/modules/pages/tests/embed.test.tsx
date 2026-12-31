// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { pickLayout, withLayout, type RecordLayout } from "@/modules/objects/layout";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const BASE = { title: "", size: "full", column: 0, layout_columns: 2, object_id: null, filters: { op: "and", items: [] }, columns: [], sort: "", desc: false, limit: 20, metric: "count", field: "", group_by: "", by_month: false, chart: "bar", param: "", key_field: "", related: [], text: "" };
const CHAT = { ...BASE, id: "c", type: "chat", title: "Pomoc", agent_id: "a1", greeting: "Dzień dobry, w czym pomóc?", height: 400, show_history: true };
const FORM = { ...BASE, id: "f", type: "form", title: "Nowy klient", object_id: "o1", form_mode: "create", submit_label: "Dodaj klienta", success_text: "" };
const page = (components: unknown[]) => ({ json: { id: "p1", name: "Strona", description: "", version: 1, can_edit: false, components } });
const FIELDS = [
  { key: "nazwa", label: "Nazwa", type: "text", required: true, unique: true, filterable: false, options: [], section: "Firma" },
  { key: "obrot", label: "Obrót", type: "number", required: false, unique: false, filterable: false, options: [], section: "Firma" },
];

describe("Chat z agentem na stronie", () => {
  it("powitanie, pierwsza wiadomość zakłada rozmowę przez API strony i pokazuje odpowiedź", async () => {
    const user = userEvent.setup();
    const message = { id: "r1", agent_id: "a1", conversation_id: "k1", status: "succeeded", prompt: "Jaki mam limit?", result_text: "Limit to 5000 zł.", error: null, model: null, runtime_version: null, cost_usd: null, num_turns: 1, created_at: "2026-12-21T10:00:00Z", started_at: null, finished_at: null, attachments: [] };
    const conv = { id: "k1", agent_id: "a1", title: "Nowa rozmowa", favorite: false, created_at: "2026-12-21T10:00:00Z", updated_at: "2026-12-21T10:00:00Z", messages: [], pending_attachments: [] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => page([CHAT]),
      "GET /pages/p1/components/c/chat": () => ({ json: { agent: { id: "a1", name: "Doradca", color: "teal" }, greeting: CHAT.greeting, conversations: [] } }),
      "POST /pages/p1/components/c/chat": () => ({ status: 201, json: conv }),
      "POST /pages/p1/components/c/chat/k1/messages": () => ({ status: 201, json: message }),
      "GET /pages/p1/components/c/chat/k1": () => ({ json: { ...conv, messages: [message] } }),
      "GET /runs/r1": () => ({ json: { ...message, events: [] } }),
      "GET /runs/r1/artifacts": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    expect(await screen.findByText("Dzień dobry, w czym pomóc?")).toBeInTheDocument();
    expect(await screen.findByText("Doradca")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Wiadomość do agenta"), "Jaki mam limit?{Enter}");
    expect(await screen.findByText("Limit to 5000 zł.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST" && c.path.endsWith("/messages"))?.body).toEqual({ text: "Jaki mam limit?" });
    // tylko API strony, bez rozmów agenta wymagających prawa uruchamiania
    expect(calls.some((c) => c.path.startsWith("/conversations") || c.path.startsWith("/agents/"))).toBe(false);
  });

  it("wcześniejsze rozmowy otwierają się z listy historii", async () => {
    const user = userEvent.setup();
    const old = { id: "k0", agent_id: "a1", title: "Pytanie o fakturę", favorite: false, created_at: "2026-12-20T10:00:00Z", updated_at: "2026-12-20T10:00:00Z" };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => page([CHAT]),
      "GET /pages/p1/components/c/chat": () => ({ json: { agent: { id: "a1", name: "Doradca", color: null }, greeting: "", conversations: [old] } }),
      "GET /pages/p1/components/c/chat/k0": () => ({ json: { ...old, messages: [{ id: "r0", agent_id: "a1", conversation_id: "k0", status: "succeeded", prompt: "Gdzie faktura?", result_text: "W skrzynce.", error: null, model: null, runtime_version: null, cost_usd: null, num_turns: 1, created_at: old.created_at, started_at: null, finished_at: null }], pending_attachments: [] } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    await user.click(await screen.findByRole("button", { name: "Wcześniejsze rozmowy" }));
    await user.click(within(screen.getByRole("list", { name: "Wcześniejsze rozmowy" })).getByRole("button", { name: /Pytanie o fakturę/ }));
    expect(await screen.findByText("Gdzie faktura?")).toBeInTheDocument();
  });
});

describe("Formularz na stronie", () => {
  it("nowy rekord: pola z układu, błąd przy polu, a po zapisie komunikat i czysty formularz", async () => {
    const user = userEvent.setup();
    let attempt = 0;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => page([FORM]),
      "GET /pages/p1/components/f/form": () => ({ json: { object: "Klient", mode: "create", pick: false, fields: FIELDS, sections: [{ title: "Firma", columns: 2 }], record_id: null, values: {} } }),
      "POST /pages/p1/components/f/form": () =>
        (attempt += 1) === 1 ? { status: 422, json: { error: { code: "validation", message: "Popraw dane rekordu.", issues: [{ code: "objects.unique", message: "Taka nazwa już jest.", path: "data.nazwa" }] } } } : { status: 201, json: { id: "r9" } },
    });
    renderApp(<App />, { route: "/pages/p1" });
    await user.type(await screen.findByLabelText(/^Nazwa/), "Delta");
    await user.type(screen.getByLabelText(/^Obrót/), "7");
    await user.click(screen.getByRole("button", { name: "Dodaj klienta" }));
    expect(await screen.findByText("Taka nazwa już jest.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dodaj klienta" }));
    expect(await screen.findByText("Rekord dodany.")).toBeInTheDocument();
    const posts = calls.filter((c) => c.method === "POST");
    // liczby zamienia na wartości serwer (walidacja formularza obiektu)
    expect(posts[1]?.body).toEqual({ data: { nazwa: "Delta", obrot: "7" } });
    await waitFor(() => expect(screen.getByLabelText(/^Nazwa/)).toHaveValue(""));
  });

  it("zmiana rekordu: wybór w oknie z szukaniem, wartości rekordu i zapis zmian", async () => {
    const user = userEvent.setup();
    const edit = { ...FORM, form_mode: "edit", submit_label: "" };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => page([edit]),
      "GET /pages/p1/components/f/form": () => ({ json: { object: "Klient", mode: "edit", pick: true, fields: FIELDS.slice(1), sections: [{ title: "Firma", columns: 2 }], record_id: null, values: {} } }),
      "GET /pages/p1/components/f/form?record_id=r1": () => ({ json: { object: "Klient", mode: "edit", pick: true, fields: FIELDS.slice(1), sections: [{ title: "Firma", columns: 2 }], record_id: "r1", title: "Acme", values: { obrot: 100 } } }),
      "GET /pages/p1/components/f/form/records": () => ({ json: { items: [{ id: "r1", name: "Acme" }, { id: "r2", name: "Beta" }], total: 2 } }),
      "PUT /pages/p1/components/f/form/r1": () => ({ json: { id: "r1" } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    await user.click(await screen.findByRole("button", { name: "Wybierz rekord: Nowy klient" }));
    const dialog = await screen.findByRole("dialog", { name: "Wybierz rekord" });
    await user.click(await within(dialog).findByRole("radio", { name: "Acme" }));
    const field = await screen.findByLabelText(/^Obrót/);
    await waitFor(() => expect(field).toHaveValue(100));
    await user.clear(field);
    await user.type(field, "120");
    await user.click(screen.getByRole("button", { name: "Zapisz zmiany" }));
    expect(await screen.findByText("Zmiany zapisane.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ data: { obrot: "120" } });
  });
});

describe("Układy rekordu", () => {
  it("układ ustala kolejność i sekcje pól, a wymagane spoza układu dochodzą na końcu", () => {
    const layout: RecordLayout = { key: "k", name: "Krótki", default: true, sections: [{ title: "Liczby", columns: 1, fields: ["obrot"] }] };
    const { fields, sections } = withLayout(FIELDS, [{ title: "Firma", columns: 2 }], layout);
    expect(fields.map((f) => [f.key, f.section])).toEqual([
      ["obrot", "Liczby"],
      ["nazwa", ""],
    ]);
    expect(sections).toEqual([
      { title: "Liczby", columns: 1 },
      { title: "", columns: 2 },
    ]);
    expect(withLayout(FIELDS, null, null).fields).toBe(FIELDS);
  });

  it("pierwszy układ z pasującym warunkiem wygrywa z domyślnym", () => {
    const layout = (name: string, value: string, isDefault = false): RecordLayout => ({ key: name, name, default: isDefault, sections: [], when: { op: "and", items: value ? [{ field: "obrot", op: "gt", value }] : [] } });
    const layouts = [layout("Duży", "100"), layout("Średni", "5"), layout("Zwykły", "", true)];
    const fields = [{ key: "obrot", type: "number" }];
    const picked = (obrot: unknown) => pickLayout(layouts, { obrot }, fields)?.name;
    expect([picked("500"), picked("6"), picked("5"), picked("")]).toEqual(["Duży", "Średni", "Zwykły", "Zwykły"]);
    // warunek na polu, którego rekord nie ma, nie włącza układu
    expect(pickLayout([layout("Duży", "1")], { obrot: 5 }, [])).toBeNull();
  });

  it("nowy układ: pola z palety i domyślność trafiają do zapisu układów", async () => {
    const user = userEvent.setup();
    const detail = { id: "o1", key: "klient", name: "Klient", description: "", version: 1, published_version: 1, has_unpublished_changes: false, fields: FIELDS.map((f) => ({ ...f, section: "" })), sections: null, layouts: [] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: detail }),
      "PUT /objects/o1/layouts": () => ({ json: detail }),
    });
    renderApp(<App />, { route: "/config/objects/o1/layouts/_new" });
    const name = await screen.findByLabelText(/^Nazwa układu/);
    await waitFor(() => expect(name).toHaveValue("Układ 1"));
    await user.clear(name);
    await user.type(name, "Krótki");
    await user.click(screen.getByRole("switch", { name: "Domyślny" }));
    await user.type(screen.getByLabelText("Nazwa sekcji 1"), "Liczby");
    await user.click(screen.getByRole("button", { name: "Dodaj pole: Obrót" }));
    expect(screen.queryByRole("button", { name: "Dodaj pole: Obrót" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({
        layouts: [{ key: "", name: "Krótki", default: true, when: { op: "and", items: [] }, sections: [{ title: "Liczby", columns: 2, fields: ["obrot"] }] }],
      }),
    );
  });
});

const builderApi = (layouts: unknown[]) =>
  mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
    "GET /objects/o1": () => ({ json: { id: "o1", name: "Klient", fields: FIELDS, sections: [{ title: "Firma", columns: 2 }], layouts } }),
    "GET /objects/o1?live=true": () => ({ json: { id: "o1", name: "Klient", fields: FIELDS, sections: [{ title: "Firma", columns: 2 }], layouts } }),
    "POST /pages": () => ({ status: 201, json: { id: "p1", name: "Edycja", description: "", version: 1, can_edit: true, components: [] } }),
    "GET /pages": () => ({ json: { items: [], total: 0 } }),
  });
const saved = (calls: ReturnType<typeof mockApi>) => (calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { components: unknown[] } | undefined)?.components;
async function addForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(/^Nazwa \*/), "Edycja");
  await user.dblClick(screen.getByRole("button", { name: "Dodaj: Formularz" }));
  await user.click(await screen.findByRole("button", { name: "Wybierz: Obiekt" }));
  await user.click(await within(await screen.findByRole("dialog", { name: "Obiekt" })).findByRole("radio", { name: "Klient" }));
}

describe("Builder: chat i formularz", () => {
  it("formularz zmiany rekordu z filtra strony i układem trafia do zapisu", async () => {
    const user = userEvent.setup();
    const calls = builderApi([{ key: "krotki", name: "Krótki", default: false, sections: [{ title: "Liczby", columns: 1, fields: ["obrot"] }] }]);
    renderApp(<App />, { route: "/config/pages/new" });
    await addForm(user);
    await user.click(screen.getByRole("radio", { name: "Zmiana rekordu" }));
    await user.click(await screen.findByRole("button", { name: "Wybierz: Układ rekordu" }));
    await user.click(await within(await screen.findByRole("dialog", { name: "Układ rekordu" })).findByRole("radio", { name: /^Krótki/ }));
    expect(await screen.findByRole("region", { name: "Liczby" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Napis na przycisku"), "Zapisz klienta");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(await screen.findByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved(calls)).toMatchObject([{ type: "form", object_id: "o1", form_mode: "edit", layout: "krotki", submit_label: "Zapisz klienta", sections: [], param: "", key_field: "" }]));
  });

  it("pola układa się w kreatorze: ukrycie pola i własna etykieta zapisują własny układ", async () => {
    const user = userEvent.setup();
    const calls = builderApi([]);
    renderApp(<App />, { route: "/config/pages/new" });
    await addForm(user);
    await user.click(await screen.findByRole("button", { name: "Usuń z układu: Obrót" }));
    expect(screen.getByRole("button", { name: "Dodaj pole: Obrót" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Etykieta"), "Firma klienta");
    await user.type(within(dialog).getByLabelText("Podpowiedź"), "Pełna nazwa");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(await screen.findByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(saved(calls)).toMatchObject([{ type: "form", layout: "", columns: [], sections: [{ title: "Firma", fields: [{ key: "nazwa", label: "Firma klienta", help: "Pełna nazwa" }] }] }]));
  });

  it("chat: agent z okna wyboru, powitanie i wysokość trafiają do zapisu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
      "GET /agents": () => ({ json: { items: [{ id: "a1", name: "Doradca", role: "Odpowiada klientom" }], total: 1 } }),
      "GET /folders": () => ({ json: { items: [] } }),
      "POST /pages": () => ({ status: 201, json: { id: "p1", name: "Pomoc", description: "", version: 1, can_edit: true, components: [] } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Pomoc");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Chat z agentem" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    await user.click(within(dialog).getByRole("button", { name: "Wybierz: Agent" }));
    await user.click(await within(await screen.findByRole("dialog", { name: "Agent" })).findByRole("radio", { name: /Doradca/ }));
    expect(await within(dialog).findByRole("button", { name: "Wybierz: Agent" })).toHaveTextContent("Doradca");
    await user.type(within(dialog).getByLabelText("Powitanie"), "Cześć");
    const height = within(dialog).getByLabelText("Wysokość (px)");
    await user.clear(height);
    await user.type(height, "600");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { components: unknown[] };
      expect(body.components).toMatchObject([{ type: "chat", agent_id: "a1", greeting: "Cześć", height: 600, show_history: true }]);
    });
  });
});
