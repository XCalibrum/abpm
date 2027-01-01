// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";

const BASE = { title: "", size: "full", column: 0, layout_columns: 2, object_id: "o1", filters: [], columns: [], sort: "", desc: false, limit: 20, metric: "count", field: "", group_by: "", by_month: false, chart: "bar", param: "", key_field: "", related: [], text: "" };
const PAGE = {
  id: "p1",
  name: "Raport",
  description: "",
  version: 1,
  can_edit: true,
  components: [
    { ...BASE, id: "wybor", type: "filter", title: "Segment", param: "segment", field: "segment" },
    { ...BASE, id: "liczba", type: "kpi", title: "Klienci", size: "half" },
    { ...BASE, id: "wykres", type: "chart", title: "Obrót wg segmentu", group_by: "segment", metric: "sum", field: "obrot", size: "half" },
    { ...BASE, id: "tab", type: "table", title: "Najwięksi", columns: ["nazwa"] },
    { ...BASE, id: "opis", type: "markdown", text: "Uwagi do raportu" },
  ],
};

const SECTIONED = [
  { ...BASE, id: "s", type: "section", title: "Podsumowanie", object_id: null, layout_columns: 3 },
  { ...BASE, id: "a", type: "kpi", title: "A", column: 1 },
  { ...BASE, id: "b", type: "kpi", title: "B", column: 2 },
];

/** Wybór w oknie z szukaniem: przycisk „Wybierz: <pole>” i opcja w oknie o tytule pola. */
async function choose(user: ReturnType<typeof userEvent.setup>, scope: HTMLElement, label: string, option: string) {
  await user.click(await within(scope).findByRole("button", { name: `Wybierz: ${label}` }));
  await user.click(await within(await screen.findByRole("dialog", { name: label })).findByRole("radio", { name: option }));
}

describe("Strony", () => {
  it("lista pokazuje strony, a przycisk nowej strony tylko z uprawnieniem", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /pages": () => ({ json: { items: [{ id: "p1", name: "Raport", description: "Miesięczny", version: 1, component_count: 5 }], total: 1 } }) });
    renderApp(<App />, { route: "/pages" });
    expect(await screen.findByRole("link", { name: /^Raport/ })).toHaveTextContent("5 komponentów");
    // oglądanie jest w „Pracy”, a tworzenie i edycja w Konfiguracji
    expect(screen.queryByRole("link", { name: /Nowa strona/ })).not.toBeInTheDocument();
  });

  it("w Pracy nie widać strony bez komponentów", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /pages": () => ({ json: { items: [{ id: "p1", name: "Raport", description: "", version: 1, component_count: 2 }, { id: "p2", name: "Pusta", description: "", version: 1, component_count: 0 }], total: 2 } }) });
    renderApp(<App />, { route: "/pages" });
    expect(await screen.findByRole("link", { name: /^Raport/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Pusta/ })).not.toBeInTheDocument();
  });

  it("oglądanie ma te same foldery co edycja, bez pustych i bez zmieniania, a strona prowadzi z powrotem do folderu", async () => {
    const folder = (id: string, name: string, parent_id: string | null = null) => ({ id, name, parent_id, editable: true });
    const page = (n: number, folder_id: string | null, component_count = 1) => ({ id: `p${n}`, name: `Strona ${n}`, description: "", version: 1, component_count, folder_id });
    // ponad 100 stron: lista pobiera resztę kolejnym zapytaniem
    const many = [page(1, "f2"), page(2, "f3", 0), page(3, "cudzy"), ...Array.from({ length: 99 }, (_, i) => page(i + 10, "f4"))];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /folders": () => ({ json: { items: [folder("f1", "Analityka"), folder("f2", "Sklep", "f1"), folder("f3", "Tylko puste"), folder("f4", "Duży")] } }),
      "GET /pages": (_b, _i, url) => {
        const offset = Number(url.searchParams.get("offset") ?? 0);
        return { json: { items: many.slice(offset, offset + 100), total: many.length } };
      },
      "GET /pages/p1": () => ({ json: { ...page(1, "f2"), components: [], can_edit: true } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/pages" });
    // strona z folderu, którego ta osoba nie widzi, leży na wierzchu
    expect(await screen.findByRole("link", { name: /^Strona 3/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Duży/ })).toHaveTextContent("99");
    expect(screen.queryByText("Tylko puste")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Strona 1$/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Nowy folder" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Edytuj folder/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: /^Analityka/ }));
    await user.click(await screen.findByRole("link", { name: /^Sklep/ }));
    await user.click(await screen.findByRole("link", { name: /^Strona 1/ }));
    expect(await screen.findByRole("link", { name: "Sklep" })).toHaveAttribute("href", "/pages?folder=f2");
  });

  it("w Konfiguracji widać stronę bez komponentów, bo tam ją uzupełniasz albo usuwasz", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /pages": () => ({ json: { items: [{ id: "p2", name: "Pusta", description: "", version: 1, component_count: 0 }], total: 1 } }) });
    renderApp(<App />, { route: "/config/pages" });
    expect(await screen.findByRole("link", { name: /^Pusta/ })).toBeInTheDocument();
  });

  it("Edycja stron w Konfiguracji: kafelki prowadzą do edytora, jest przycisk nowej strony", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /pages": () => ({ json: { items: [{ id: "p1", name: "Raport", description: "", version: 1, component_count: 5 }], total: 1 } }) });
    renderApp(<App />, { route: "/config/pages" });
    expect(await screen.findByRole("link", { name: /^Raport/ })).toHaveAttribute("href", "/config/pages/p1");
    expect(screen.getByRole("link", { name: /Nowa strona/ })).toHaveAttribute("href", "/config/pages/new");
  });

  it("widok pokazuje KPI, wykres i tabelę, a wybór w filtrze strony odświeża dane z parametrem", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: PAGE }),
      "GET /pages/p1/components/wybor/data": () => ({ json: { param: "segment", options: ["A", "B"] } }),
      "GET /pages/p1/components/liczba/data": () => ({ json: { value: 3, metric: "count", count: 3 } }),
      "GET /pages/p1/components/wykres/data": () => ({ json: { kind: "bar", points: [{ label: "A", value: 150 }, { label: "B", value: 30 }], truncated: false } }),
      "GET /pages/p1/components/tab/data": () => ({ json: { columns: [{ key: "nazwa", label: "Nazwa", type: "text" }], rows: [{ id: "r1", nazwa: "Acme" }], total: 5 } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    expect(await screen.findByLabelText("Klienci: 3")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "A: 150" })).toBeInTheDocument();
    expect(within(await screen.findByRole("table", { name: "Najwięksi" })).getByText("Acme")).toBeInTheDocument();
    expect(screen.getByText("Pokazano 1 z 5")).toBeInTheDocument();
    expect(screen.getByText("Uwagi do raportu")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "A" }));
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/pages/p1/components/liczba/data?params=") && decodeURIComponent(c.path).includes('"segment":"A"'))).toBe(true));
  });

  it("kolejna strona listy i wybór w filtrze pokazują loader nad dotychczasowymi danymi, aż przyjdą nowe", async () => {
    const user = userEvent.setup();
    const waiting: (() => void)[] = [];
    const hold = () => new Promise<void>((resolve) => waiting.push(resolve));
    const release = () => waiting.splice(0).forEach((go) => go());
    const columns = [{ key: "nazwa", label: "Nazwa", type: "text" }];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: { ...PAGE, components: PAGE.components.map((c) => (c.id === "tab" ? { ...c, paginate: true, limit: 1 } : c)) } }),
      "GET /pages/p1/components/wybor/data": () => ({ json: { param: "segment", options: ["A", "B"] } }),
      "GET /pages/p1/components/liczba/data": async (_body, _init, url) => {
        if (!url.search) return { json: { value: 3, metric: "count", count: 3 } };
        await hold();
        return { json: { value: 2, metric: "count", count: 2 } };
      },
      "GET /pages/p1/components/wykres/data": () => ({ json: { kind: "bar", points: [], truncated: false } }),
      "GET /pages/p1/components/tab/data": async (_body, _init, url) => {
        if (!url.searchParams.get("offset")) return { json: { columns, rows: [{ id: "r1", nazwa: "Acme" }], total: 2 } };
        await hold();
        return { json: { columns, rows: [{ id: "r2", nazwa: "Beta" }], total: 2 } };
      },
    });
    renderApp(<App />, { route: "/pages/p1" });
    await screen.findByRole("table", { name: "Najwięksi" });
    await screen.findByLabelText("Klienci: 3");
    await waitFor(() => expect(screen.queryByTestId("progress-status")).not.toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "Następna strona" }));
    expect(await screen.findByTestId("progress-status")).toHaveTextContent("Wczytywanie");
    expect(within(screen.getByRole("table", { name: "Najwięksi" })).getByText("Acme")).toBeInTheDocument();
    release();
    expect(await within(screen.getByRole("table", { name: "Najwięksi" })).findByText("Beta")).toBeInTheDocument();
    expect(screen.queryByTestId("progress-status")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "A" }));
    expect(await screen.findByTestId("progress-status")).toBeInTheDocument();
    expect(screen.getByLabelText("Klienci: 3")).toBeInTheDocument();
    release();
    expect(await screen.findByLabelText("Klienci: 2")).toBeInTheDocument();
    expect(screen.queryByTestId("progress-status")).not.toBeInTheDocument();
  });

  it("podgląd w Pracy nigdy nie ma edycji ani udostępniania, nawet dla administratora", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: { ...PAGE, can_edit: true, components: [] } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    await screen.findByRole("heading", { name: "Raport" });
    expect(screen.queryByRole("link", { name: /Edytuj|Udostępnij/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Edytuj|Udostępnij|Zapisz/ })).not.toBeInTheDocument();
  });

  it("brak dostępu (404 z serwera) pokazuje komunikat", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /pages/p9": () => ({ status: 404, json: { error: { code: "not_found", message: "Nie znaleziono: strona.", issues: [] } } }) });
    renderApp(<App />, { route: "/pages/p9" });
    expect(await screen.findByRole("alert")).toHaveTextContent("Nie znaleziono");
  });

  it("builder: komponent z palety otwiera podwidok właściwości, obiekt i miara trafiają do zapisu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klient", fields: [{ key: "obrot", label: "Obrót", type: "number" }] } }),
      "POST /pages": () => ({ status: 201, json: { ...PAGE, components: [] } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Raport");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Karta wartości" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    await choose(user, dialog, "Obiekt", "Klient");
    await user.click(within(dialog).getByRole("radio", { name: "Suma" }));
    await choose(user, dialog, "Pole liczbowe", "Obrót");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("list", { name: /Komponenty/ })).toHaveTextContent("Suma: obrot · Klient");
    await saveForm(user);
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { name: string; components: unknown[] };
      expect(body.name).toBe("Raport");
      expect(body.components).toMatchObject([{ type: "kpi", object_id: "o1", metric: "sum", field: "obrot" }]);
    });
  });

  it("builder: podwidok właściwości pokazuje typ komponentu, także gdy ma własną nazwę", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klient", fields: [] } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.dblClick(await screen.findByRole("button", { name: "Dodaj: Karta wartości" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    // nowa karta nie ma nazwy, typ widać po kickerze i tytule
    expect(within(dialog).getAllByText("Karta wartości").length).toBeGreaterThanOrEqual(1);
    // po nadaniu nazwy typ nadal jest widoczny w nagłówku okna
    await user.type(within(dialog).getByLabelText(/^Tytuł/), "Klienci");
    expect(within(dialog).getByText("Karta wartości")).toBeInTheDocument();
  });

  it("builder: filtr komponentu w podwidoku, grupa LUB i pole z okna wyboru, zapis jako drzewo", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klient", fields: [{ key: "obrot", label: "Obrót", type: "number" }] } }),
      "POST /pages": () => ({ status: 201, json: { ...PAGE, components: [] } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Raport");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Karta wartości" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    await choose(user, dialog, "Obiekt", "Klient");
    await user.click(await within(dialog).findByRole("button", { name: /^Edytuj filtr/ }));
    const box = await screen.findByRole("dialog", { name: /^Filtry/ });
    await user.click(within(box).getByRole("button", { name: "Dodaj warunek: Grupa 1" }));
    await user.click(within(box).getByRole("button", { name: "Dodaj grupę: Grupa 1" }));
    expect(within(box).getByRole("group", { name: "Grupa 2" })).toBeInTheDocument();
    await user.click(within(box).getByRole("button", { name: "Pole: Warunek 1 w grupie 1" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Wybierz pole" })).getByRole("button", { name: "Obrót" }));
    await user.type(within(box).getByLabelText("Wartość: Warunek 1 w grupie 1"), "5");
    await user.click(within(box).getByRole("button", { name: "Gotowe" }));
    expect(within(dialog).getByTestId("filter-summary")).toHaveTextContent("Obrót = 5 I Wybierz pole");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await saveForm(user);
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { components: { filters: { op: string; items: { op?: string; field?: string }[] } }[] };
      const f = body.components[0]?.filters;
      expect(f?.op).toBe("and");
      expect(f?.items[0]).toMatchObject({ field: "obrot", op: "eq", value: "5" });
      expect(f?.items[1]?.op).toBe("or");
    });
  });

  it("builder: sekcja to box z kolumnami, a komponent można wstawić od razu do prawej kolumny bez niczego po lewej", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klient", fields: [] } }),
      "POST /pages": () => ({ status: 201, json: { ...PAGE, components: [] } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Raport");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Sekcja" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    await user.clear(within(dialog).getByLabelText(/^Tytuł/));
    await user.type(within(dialog).getByLabelText(/^Tytuł/), "Podsumowanie");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Dodaj kolumnę: Podsumowanie" }));
    // trzy kolumny, każda z własnym polem do dodawania
    for (const k of [1, 2, 3]) expect(screen.getByRole("group", { name: `Podsumowanie: kolumna ${k}` })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Dodaj komponent \(Podsumowanie, kolumna 3\)/ }));
    await user.click(await screen.findByRole("button", { name: /^Karta wartości/ }));
    const props = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    await choose(user, props, "Obiekt", "Klient");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    const right = screen.getByRole("group", { name: "Podsumowanie: kolumna 3" });
    expect(within(right).getByRole("list", { name: /Komponenty/ })).toHaveTextContent("Karta wartości");
    expect(within(screen.getByRole("group", { name: "Podsumowanie: kolumna 1" })).queryByRole("list")).not.toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { components: { type: string; column: number; layout_columns?: number }[] };
      expect(body.components).toMatchObject([{ type: "section", layout_columns: 3 }, { type: "kpi", column: 2 }]);
    });
  });

  it("builder: kolumny sekcji przyciskami - i +, duplikowanie oraz cofnij i ponów", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }), "GET /objects/o1": () => ({ json: { id: "o1", name: "Klient", fields: [] } }) });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.dblClick(await screen.findByRole("button", { name: "Dodaj: Sekcja" }));
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Dodaj kolumnę: Sekcja" }));
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Karta wartości" }));
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    const group = (k: number) => screen.queryByRole("group", { name: `Sekcja: kolumna ${k}` });
    expect(within(group(1)!).getByRole("list")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Przenieś do prawej kolumny/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Usuń kolumnę: Sekcja" }));
    expect(group(3)).not.toBeInTheDocument();
    expect(screen.getByText("Kolumny: 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dodaj kolumnę: Sekcja" }));
    expect(group(3)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Duplikuj komponent/ }));
    expect(within(group(1)!).getAllByRole("listitem")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Cofnij" }));
    expect(within(group(1)!).getAllByRole("listitem")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Cofnij" }));
    expect(group(3)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ponów" }));
    expect(group(3)).toBeInTheDocument();
    await user.keyboard("{Control>}z{/Control}");
    expect(group(3)).not.toBeInTheDocument();
  });

  it("builder: szukanie pokazuje tylko pasujące komponenty, bez względu na polskie znaki", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /objects": () => ({ json: { items: [], total: 0 } }) });
    renderApp(<App />, { route: "/config/pages/new" });
    const palette = await screen.findByRole("complementary", { name: "Komponenty" });
    expect(within(palette).getByRole("region", { name: "Dane" })).toBeInTheDocument();
    await user.type(within(palette).getByRole("searchbox", { name: "Szukaj komponentu" }), "wartosci");
    expect(within(palette).getByRole("button", { name: "Dodaj: Karta wartości" })).toBeInTheDocument();
    expect(within(palette).queryByRole("button", { name: "Dodaj: Sekcja" })).toBeNull();
    await user.clear(within(palette).getByRole("searchbox", { name: "Szukaj komponentu" }));
    await user.type(within(palette).getByRole("searchbox", { name: "Szukaj komponentu" }), "zzzz");
    expect(within(palette).getByText("Nie ma takiego komponentu.")).toBeInTheDocument();
  });

  it("builder: niekompletny komponent jest oznaczony, a pusta strona proponuje dodanie sekcji", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /objects": () => ({ json: { items: [], total: 0 } }) });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.dblClick(await screen.findByRole("button", { name: "Dodaj: Wykres" }));
    await user.click(await screen.findByRole("button", { name: "Gotowe" }));
    expect(screen.getByText("Wybierz obiekt.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Bez sekcji" })).toBeInTheDocument();
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Sekcja" }));
    await user.click(await screen.findByRole("button", { name: "Gotowe" }));
    expect(within(screen.getByRole("group", { name: "Układ strony" })).getAllByRole("region")).toHaveLength(2);
  });

  it("podgląd układa komponenty w kolumnach sekcji, a pusta lewa kolumna zachowuje układ", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: { ...PAGE, components: SECTIONED } }),
      "GET /pages/p1/components/a/data": () => ({ json: { value: 1, metric: "count", count: 1 } }),
      "GET /pages/p1/components/b/data": () => ({ json: { value: 2, metric: "count", count: 2 } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    expect(await screen.findByRole("heading", { name: "Podsumowanie", level: 2 })).toBeInTheDocument();
    const section = screen.getByRole("region", { name: "Podsumowanie" });
    const columns = section.querySelector("div.grid")?.children as HTMLCollection;
    expect(columns).toHaveLength(3);
    expect(columns[0]?.className).toContain("hidden");
    expect(columns[1]?.textContent).toContain("A");
    expect(columns[2]?.textContent).toContain("B");
  });

  it("import pliku JSON wysyła zawartość, a błędny plik daje komunikat", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
      "POST /pages/import": () => ({ status: 201, json: { ...PAGE, id: "p8", name: "Z pliku" } }),
      "GET /pages/p8": () => ({ json: { ...PAGE, id: "p8", name: "Z pliku", components: [] } }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages" });
    const file = await screen.findByTestId("import-file");
    await user.upload(file, new File(["to nie json"], "zly.json", { type: "application/json" }));
    await waitFor(async () => expect((await screen.findAllByRole("alert")).some((a) => a.textContent?.includes("To nie jest poprawny plik JSON"))).toBe(true));
    await user.upload(file, new File([JSON.stringify({ format: "abpm.page/1", name: "Z pliku", components: [] })], "ok.json", { type: "application/json" }));
    await waitFor(() => expect((calls.find((c) => c.method === "POST" && c.path === "/pages/import")?.body as { name: string }).name).toBe("Z pliku"));
  });
});

describe("Strony: działania na wierszach powiązanych rekordów", () => {
  const REC = { ...BASE, id: "zam", type: "record", title: "Zamówienie", param: "zamowienie", key_field: "numer", related: [] };
  const PAGE_REC = { id: "p9", name: "Klient 360", description: "", version: 1, can_edit: false, components: [REC] };
  const DATA = {
    empty: false,
    id: "r1",
    fields: [{ key: "numer", label: "Numer", type: "text", value: "Z1" }],
    related: [{ title: "Wysyłki", columns: [{ key: "status", label: "Status", type: "text" }], total: 1, rows: [{ id: "w1", status: "Błąd", _run: "run1", _retry: true, _result: "Z1" }] }],
  };

  it("wiersz z błędem ma linki Wyniki i Przebieg oraz Ponów po potwierdzeniu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p9": () => ({ json: PAGE_REC }),
      "GET /pages/p9/components/zam/data": () => ({ json: DATA }),
      "POST /process-runs/run1/retry": () => ({ status: 201, json: { id: "run2" } }),
    });
    renderApp(<App />, { route: "/pages/p9?zamowienie=Z1" });
    expect((await screen.findAllByRole("link", { name: "Wyniki" }))[0]).toHaveAttribute("href", "/tasks/results?subject=Z1");
    expect(screen.getAllByRole("link", { name: "Przebieg" })[0]).toHaveAttribute("href", "/runs/run1");
    await user.click(screen.getAllByRole("button", { name: "Ponów" })[0] as HTMLElement);
    await user.click(await screen.findByRole("button", { name: "Ponów", hidden: false }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path.includes("/process-runs/run1/retry"))).toBe(true));
  });
});
