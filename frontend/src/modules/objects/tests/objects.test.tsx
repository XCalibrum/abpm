// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";
import { displayValue, type ObjectField } from "../ObjectsPage";

const KLIENT = { id: "o1", key: "klient", name: "Klient", description: "", version: 2, published_version: 2, has_unpublished_changes: false, field_count: 2 };
const DETAIL = {
  ...KLIENT,
  fields: [
    { key: "nazwa", label: "Nazwa", type: "text", required: true, unique: true, filterable: false, options: [] },
    { key: "segment", label: "Segment", type: "choice", required: false, unique: false, filterable: true, options: [{ key: "a", label: "A" }, { key: "b", label: "B" }] },
  ],
};

/** Pole z palety kreatora i jego okno ustawień z wpisaną etykietą. */
async function addField(user: ReturnType<typeof userEvent.setup>, type: string, label: string) {
  await user.click(await screen.findByRole("button", { name: `Dodaj pole: ${type}` }));
  const edit = screen.getAllByRole("button", { name: "Edytuj pole" });
  await user.click(edit[edit.length - 1]!);
  const dialog = await screen.findByRole("dialog");
  const input = within(dialog).getByLabelText(/^Etykieta/);
  await user.clear(input);
  await user.type(input, label);
  return dialog;
}

describe("Obiekty", () => {
  it("lista pokazuje obiekty z liczbą pól i wersją", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /objects": () => ({ json: { items: [KLIENT], total: 1 } }) });
    renderApp(<App />, { route: "/config/objects" });
    const tile = await screen.findByRole("link", { name: /^Klient/ });
    expect(tile).toHaveTextContent("2 pól");
    expect(tile).toHaveTextContent("v2");
    expect(screen.getByRole("link", { name: "Dane: Klient" })).toHaveAttribute("href", "/config/objects/o1/data");
  });

  it("widok zaawansowany: ApiName obiektu i pola wylicza się z nazwy i etykiety, a ręczna zmiana jest wysyłana", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /objects": () => ({ status: 201, json: DETAIL }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/objects/new" });
    const api = await screen.findByLabelText("ApiName");
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Duży klient");
    expect(api).toHaveValue("duzy_klient");
    await user.clear(api);
    await user.type(api, "customer");
    await user.type(screen.getByLabelText(/^Nazwa \*/), " 2");
    expect(api).toHaveValue("customer");
    const dialog = await addField(user, "Tekst", "Nazwa firmy");
    expect(within(dialog).getByLabelText("ApiName")).toHaveValue("nazwa_firmy");
    await user.keyboard("{Escape}");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ key: "customer", fields: [{ key: "", label: "Nazwa firmy" }] }));
    localStorage.removeItem("abpm.advanced");
  });

  it("cudzy obiekt: kafelek bez edycji i udostępniania, a w środku sam podgląd pól", async () => {
    const user = userEvent.setup();
    const foreign = { editable: false, visibility: "public" };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ ...KLIENT, ...foreign }], total: 1 } }),
      "GET /objects/o1": () => ({ json: { ...DETAIL, ...foreign } }),
    });
    renderApp(<App />, { route: "/config/objects" });
    await user.click(await screen.findByRole("link", { name: /^Klient/ }));
    expect(await screen.findByText("Definicję zmienia właściciel obiektu.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Usuń obiekt" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Usuń: Klient/ })).not.toBeInTheDocument();
    expect(calls.filter((c) => c.method !== "GET")).toHaveLength(0);
  });

  it("kafelek obiektu ze zmianami pokazuje znacznik szkicu, a nieopublikowany osobny znacznik", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ ...KLIENT, has_unpublished_changes: true }, { ...KLIENT, id: "o2", key: "zlecenie", name: "Zlecenie", published_version: null }], total: 2 } }),
    });
    renderApp(<App />, { route: "/config/objects" });
    expect(await screen.findByRole("link", { name: /^Klient/ })).toHaveTextContent("v2 · szkic ze zmianami");
    expect(screen.getByRole("link", { name: /^Zlecenie/ })).toHaveTextContent("Szkic niepublikowany");
  });

  it("publikacja obiektu to podwidok z notatką, a historia pozwala przywrócić wersję do szkicu", async () => {
    let sent: unknown = null;
    let restored = false;
    const detail = { ...KLIENT, fields: [], published_version: 2, has_unpublished_changes: true };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: detail }),
      "POST /objects/o1/publish": (body) => ((sent = body), { json: detail }),
      "GET /objects/o1/versions": () => ({ json: { published_version: 2, items: [{ version: 2, note: "druga", created_at: "2026-11-24T10:00:00Z" }, { version: 1, note: "", created_at: "2026-11-20T10:00:00Z" }] } }),
      "POST /objects/o1/versions/1/restore": () => ((restored = true), { json: detail }),
    });
    const user = userEvent.setup();
    const view = renderApp(<App />, { route: "/config/objects/o1/publish" });
    await user.type(await screen.findByLabelText("Notatka do wersji"), "dodano pole");
    await user.click(screen.getByRole("button", { name: "Opublikuj" }));
    await waitFor(() => expect(sent).toEqual({ note: "dodano pole" }));
    view.unmount();
    renderApp(<App />, { route: "/config/objects/o1/history" });
    expect(await screen.findByText("druga")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przywróć do szkicu: v1" }));
    await waitFor(() => expect(restored).toBe(true));
  });

  it("nowy obiekt: pole z palety kreatora, opcje i nazwa sekcji, a zapis wysyła je razem", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /objects": () => ({ status: 201, json: DETAIL }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/objects/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Klient");
    await user.type(screen.getByLabelText("Nazwa sekcji 1"), "Dane handlowe");
    const dialog = await addField(user, "Wybór jednej opcji", "Segment");
    await user.type(within(dialog).getByLabelText("Opcja 1"), "Bardzo wysoki");
    await user.type(within(dialog).getByLabelText("Opcja 2"), "Niski");
    await user.click(within(dialog).getByRole("switch", { name: "Filtrowalne" }));
    await user.keyboard("{Escape}");
    expect(screen.getByRole("region", { name: "Dane handlowe" })).toHaveTextContent("Segment");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Klient", description: "", fields: [{ key: "", label: "Segment", type: "choice", required: false, unique: false, filterable: true, options: [{ key: "bardzo_wysoki", label: "Bardzo wysoki" }, { key: "niski", label: "Niski" }], ref_object: "", section: "Dane handlowe" }], sections: [{ title: "Dane handlowe", columns: 1, halign: "left", valign: "top", images: [] }] }));
  });

  it("pole poufne: wyłącza unikalne i filtrowalne, zapis wysyła confidential", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /objects": () => ({ status: 201, json: DETAIL }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/objects/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Osoba");
    const dialog = await addField(user, "Tekst", "PESEL");
    await user.click(within(dialog).getByRole("switch", { name: "Filtrowalne" }));
    await user.click(within(dialog).getByRole("switch", { name: "Poufne" }));
    expect(within(dialog).getByRole("switch", { name: "Filtrowalne" })).toBeDisabled();
    expect(within(dialog).getByRole("switch", { name: "Filtrowalne" })).toHaveAttribute("aria-checked", "false");
    expect(within(dialog).getByRole("switch", { name: "Unikalne" })).toBeDisabled();
    expect(within(dialog).getByText(/Agent dostaje \[POUFNE\]/)).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await saveForm(user);
    await waitFor(() => expect((calls.find((c) => c.method === "POST")?.body as { fields: unknown[] }).fields[0]).toMatchObject({ label: "PESEL", confidential: true, unique: false, filterable: false }));
  });

  it("widok zaawansowany: ApiName zapisanego obiektu da się zmienić, a kolizja z serwera pokazuje się pod polem", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: DETAIL }),
      "PUT /objects/o1": () => ({ status: 422, json: { error: { code: "validation", message: "Popraw obiekt.", issues: [{ code: "objects.key_taken", message: "Taki ApiName już istnieje.", path: "key" }] } } }),
    });
    renderApp(<App />, { route: "/config/objects/o1" });
    const field = await screen.findByLabelText("ApiName");
    await waitFor(() => expect(field).toHaveValue("klient"));
    expect(screen.getByText(/z dawnym ApiName/)).toBeInTheDocument();
    await user.clear(field);
    await user.type(field, "Customer");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ key: "customer" }));
    expect(await screen.findAllByText("Taki ApiName już istnieje.")).not.toHaveLength(0);
    localStorage.removeItem("abpm.advanced");
  });

  it("układ: kolumny sekcji przyciskami - i +, nowa pusta sekcja, a zapis wysyła sekcje w kolejności", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: { ...DETAIL, fields: DETAIL.fields.map((f) => ({ ...f, section: "Dane" })), sections: [{ title: "Dane", columns: 2 }] } }),
      "PUT /objects/o1": () => ({ json: DETAIL }),
    });
    renderApp(<App />, { route: "/config/objects/o1" });
    const dane = (await screen.findByLabelText("Nazwa sekcji 1")).closest("section")!;
    expect(within(dane).getByText("Kolumny: 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dodaj kolumnę w sekcji 1" }));
    await user.click(screen.getByRole("button", { name: "Dodaj kolumnę w sekcji 1" }));
    expect(within(dane).getByText("Kolumny: 4")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Dodaj kolumnę w sekcji 1" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Dodaj sekcję" }));
    await user.type(screen.getByLabelText("Nazwa sekcji 2"), "Kontakt");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ sections: [{ title: "Dane", columns: 4 }, { title: "Kontakt", columns: 1 }] }));
  });

  it("edycja wczytuje pola w sekcjach, zmiana nazwy sekcji dotyczy jej pól, a błąd typu z serwera pokazuje się przy polu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: { ...DETAIL, fields: DETAIL.fields.map((f) => ({ ...f, section: "Podstawy" })) } }),
      "PUT /objects/o1": () => ({ status: 422, json: { error: { code: "validation", message: "Popraw pola obiektu.", issues: [{ code: "objects.type_change", message: "Pola „Nazwa” nie można zmienić.", path: "fields.0.type" }] } } }),
    });
    renderApp(<App />, { route: "/config/objects/o1" });
    const section = await screen.findByRole("region", { name: "Podstawy" });
    expect(section).toHaveTextContent("Nazwa");
    expect(section).toHaveTextContent("Segment");
    await user.clear(screen.getByLabelText("Nazwa sekcji 1"));
    await user.type(screen.getByLabelText("Nazwa sekcji 1"), "Dane firmy");
    await user.click(screen.getAllByRole("button", { name: "Edytuj pole" })[0]!);
    await user.click(within(await screen.findByRole("dialog")).getByRole("radio", { name: "Data" }));
    await user.keyboard("{Escape}");
    await saveForm(user);
    expect((await screen.findAllByText(/nie można zmienić/)).length).toBeGreaterThan(0);
    const body = calls.find((c) => c.method === "PUT")?.body as { fields: { key: string; section: string; type: string }[] };
    expect(body.fields.every((f) => f.section === "Dane firmy")).toBe(true);
    expect(body.fields.map((f) => f.key)).toEqual(["nazwa", "segment"]);
    expect(body.fields[0]?.type).toBe("date");
  });
});

const REC = { id: "r1", object_id: "o1", def_version: 2, data: { nazwa: "Acme", segment: "A" }, created_by: "user:1", created_at: "2026-11-24T10:00:00Z", updated_at: "2026-11-24T10:00:00Z" };

describe("Dane obiektu", () => {
  it("tabela rekordów, filtr po polu filtrowalnym i link do eksportu CSV", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: DETAIL }),
      "GET /objects/o1/records": () => ({ json: { items: [REC], total: 1 } }),
    });
    renderApp(<App />, { route: "/config/objects/o1/data" });
    expect(await screen.findByRole("link", { name: "Acme" })).toHaveAttribute("href", "/config/objects/o1/data/r1");
    expect(screen.getByRole("link", { name: /Eksport CSV/ })).toHaveAttribute("href", expect.stringContaining("/api/objects/o1/records.csv"));
    await user.click(screen.getByRole("button", { name: /Filtry/ }));
    await user.click(screen.getByRole("button", { name: "Edytuj filtr: Filtry" }));
    const box = await screen.findByRole("dialog", { name: "Filtry" });
    await user.click(within(box).getByRole("button", { name: "Dodaj warunek: Grupa 1" }));
    await user.click(within(box).getByRole("button", { name: "Pole: Warunek 1 w grupie 1" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Wybierz pole" })).getByRole("button", { name: "Segment" }));
    await user.type(within(box).getByLabelText("Wartość: Warunek 1 w grupie 1"), "A");
    await waitFor(() => expect(calls.some((c) => c.path.includes("filters=") && decodeURIComponent(c.path).includes('"field":"segment"'))).toBe(true));
  });

  it("nowy rekord: błąd walidacji z serwera pokazuje się przy polu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: DETAIL }),
      "POST /objects/o1/records": () => ({ status: 422, json: { error: { code: "validation", message: "Popraw dane rekordu.", issues: [{ code: "objects.duplicate", message: "Nazwa: rekord z tą wartością już istnieje.", path: "data.nazwa" }] } } }),
    });
    renderApp(<App />, { route: "/config/objects/o1/data/new" });
    await user.type(await screen.findByLabelText(/Nazwa/), "Acme");
    await saveForm(user);
    expect((await screen.findAllByText(/rekord z tą wartością już istnieje/)).length).toBeGreaterThan(0);
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ data: { nazwa: "Acme" } });
  });
});

describe("Pole „Plik”", () => {
  const ZAM = {
    id: "o2",
    name: "Zamówienie",
    fields: [
      { key: "produkt", label: "Produkt", type: "text", required: true, unique: false, filterable: false, options: [] },
      { key: "obrazek", label: "Obrazek", type: "file", required: false, unique: false, filterable: false, options: [] },
    ],
  };
  const KOT = { id: "f1", name: "404.jpg", content_type: "image/jpeg", size: 2048 };

  it("tabela rekordów pokazuje miniaturę obrazu z odnośnikiem do pliku", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o2": () => ({ json: ZAM }),
      "GET /objects/o2/records": () => ({ json: { items: [{ ...REC, id: "r2", data: { produkt: "Kubek", obrazek: KOT } }], total: 1 } }),
    });
    renderApp(<App />, { route: "/config/objects/o2/data" });
    const imgs = await screen.findAllByRole("img", { name: "404.jpg" });
    expect(imgs[0]).toHaveAttribute("src", "/api/files/f1");
    expect(screen.getAllByRole("link", { name: "Otwórz plik 404.jpg" })[0]).toHaveAttribute("href", "/api/files/f1");
  });

  it("formularz rekordu wysyła plik do magazynu i zapisuje jego opis w rekordzie", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o2": () => ({ json: ZAM }),
      "POST /files": () => ({ status: 201, json: KOT }),
      "POST /objects/o2/records": () => ({ status: 201, json: { ...REC, id: "r3" } }),
    });
    renderApp(<App />, { route: "/config/objects/o2/data/new" });
    await user.type(await screen.findByLabelText(/Produkt/), "Kubek");
    await user.upload(screen.getByLabelText("Obrazek"), new File([new Uint8Array([255, 216, 255])], "404.jpg", { type: "image/jpeg" }));
    expect(await screen.findByRole("img", { name: "404.jpg" })).toHaveAttribute("src", "/api/files/f1");
    expect(calls.find((c) => c.path === "/files")?.body).toBeInstanceOf(FormData);
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/objects/o2/records")?.body).toEqual({ data: { produkt: "Kubek", obrazek: KOT } }));
  });
});

describe("Etykiety opcji", () => {
  it("lista rekordów pokazuje etykiety opcji zamiast zapisanych kluczy", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: { ...DETAIL, fields: [{ key: "segment", label: "Segment", type: "choice", required: false, unique: false, filterable: false, options: [{ key: "duzy_klient", label: "Duży klient" }] }, { key: "tagi", label: "Tagi", type: "multi", required: false, unique: false, filterable: false, options: [{ key: "pilne", label: "Pilne sprawy" }, { key: "inne", label: "Inne" }] }] } }),
      "GET /objects/o1/records": () => ({ json: { items: [{ ...REC, data: { segment: "duzy_klient", tagi: ["pilne", "inne"] } }], total: 1 } }),
    });
    renderApp(<App />, { route: "/config/objects/o1/data" });
    expect((await screen.findAllByText("Duży klient")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Pilne sprawy, Inne").length).toBeGreaterThan(0);
    expect(screen.queryByText("duzy_klient")).not.toBeInTheDocument();
  });
});

describe("Odwołania między obiektami", () => {
  it("displayValue pokazuje nazwę rekordu zamiast identyfikatora", () => {
    const field: ObjectField = { key: "firma", label: "Firma", type: "reference", required: false, unique: false, filterable: false, options: [], ref_object: "o1" };
    expect(displayValue(field, "r1", { r1: "Acme" })).toBe("Acme");
    expect(displayValue(field, "r2", { r1: "Acme" })).toBe("r2");
  });
});

describe("Układ formularza rekordu", () => {
  it("formularz rekordu idzie za układem obiektu: kolejność sekcji i kolumny, puste sekcje pominięte", async () => {
    const { formFor } = await import("../RecordFields");
    const f = (key: string, section: string) => ({ key, label: key, type: "text" as const, required: false, unique: false, filterable: false, options: [], section });
    const form = formFor([f("a", "Dane"), f("b", ""), f("c", "Kontakt")], {}, [{ title: "Kontakt", columns: 3 }, { title: "Pusta", columns: 1 }, { title: "Dane", columns: 1 }]);
    expect(form.sections.map((s) => [s.title, s.columns, s.fields.map((x) => x.key)])).toEqual([
      ["Kontakt", 3, ["c"]],
      ["Dane", 1, ["a"]],
      ["", 1, ["b"]],
    ]);
  });
});

describe("Rekord jako wejście procesu", () => {
  it("play przy rekordzie pokazuje procesy dla obiektu, a wybór od razu uruchamia z id rekordu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: DETAIL }),
      "GET /objects/o1/records/r1": () => ({ json: REC }),
      "GET /processes/accepting-record/o1": () => ({ json: { items: [{ id: "p1", name: "Analiza klienta", description: "", input_key: "klient", direct: true }] } }),
      "POST /process-runs": () => ({ status: 201, json: { id: "run1" } }),
    });
    renderApp(<App />, { route: "/config/objects/o1/data/r1" });
    await user.click(await screen.findByRole("button", { name: "Uruchom proces" }));
    await user.click(await screen.findByRole("button", { name: /Analiza klienta/ }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ process_id: "p1", values: { klient: "r1" } }));
  });
});

describe("Widoki listy rekordów", () => {
  const VIEW = { id: "v1", name: "Segment A", columns: ["segment"], filters: { op: "and", items: [{ field: "segment", op: "eq", value: "a" }] }, run_action: false };
  const base = {
    "GET /me": () => ({ json: ADMIN }),
    "GET /objects/o1": () => ({ json: DETAIL }),
    "GET /objects/o1/records": () => ({ json: { items: [{ ...REC, data: { nazwa: "Acme", segment: "a" } }], total: 60 } }),
  };

  it("wybór widoku zmienia kolumny i akcję, a strony proszą serwer o kolejne rekordy", async () => {
    localStorage.clear();
    const user = userEvent.setup();
    const calls = mockApi({ ...base, "GET /objects/o1/views": () => ({ json: { items: [VIEW] } }) });
    renderApp(<App />, { route: "/config/objects/o1/data" });
    // układ mobilny i tabela są w jsdom naraz
    expect(await screen.findAllByRole("button", { name: "Uruchom proces: Acme" })).toHaveLength(2);
    expect(screen.getByText("1-25 z 60")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Następna strona" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("limit=25&offset=25"))).toBe(true));
    await user.click(screen.getByRole("radio", { name: "Segment A" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("limit=25&offset=0&view=v1"))).toBe(true));
    await waitFor(() => expect(screen.queryByRole("columnheader", { name: "Nazwa" })).not.toBeInTheDocument());
    expect(screen.getByRole("columnheader", { name: "Segment" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Uruchom proces:/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Eksport CSV/ })).toHaveAttribute("href", "/api/objects/o1/records.csv?view=v1");
    localStorage.clear();
  });

  it("nowy widok: kolejność i wybór kolumn oraz akcja trafiają do zapisu", async () => {
    localStorage.clear();
    const user = userEvent.setup();
    const calls = mockApi({ ...base, "GET /objects/o1/views": () => ({ json: { items: [] } }), "POST /objects/o1/views": () => ({ status: 201, json: VIEW }) });
    renderApp(<App />, { route: "/config/objects/o1/views/new" });
    await user.type(await screen.findByLabelText(/Nazwa widoku/), "Segment A");
    (await screen.findByRole("button", { name: /Przesuń kolumnę Segment/ })).focus();
    await user.keyboard("{ArrowUp}");
    await user.click(screen.getByRole("switch", { name: "Nazwa" }));
    await user.click(screen.getByRole("switch", { name: "Nazwa" }));
    await user.click(screen.getByRole("switch", { name: /Uruchom proces/ }));
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Segment A", columns: ["segment", "nazwa"], filters: { op: "and", items: [] }, run_action: false }));
    localStorage.clear();
  });
});
