// SPDX-License-Identifier: LicenseRef-ABPM
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ComponentProps } from "react";
import { describe, expect, it } from "vitest";
import { FormBuilder } from "../FormBuilder";
import { FormFill } from "../FormFill";
import { cleanForm, duplicateField, emptyForm, initialValues, insertField, moveField, newField, problems, slugify, toPayload, uniqueKey, updateField, updateSection, alignClass, withPrefill, type Form, type FormField, setReadOnly } from "../formModel";

const FORM: Form = {
  sections: [
    {
      title: "Dane",
      fields: [
        { key: "kwota", label: "Kwota", type: "number", required: true, help: "w zł", options: [] },
        { key: "typ", label: "Typ", type: "choice", required: true, help: "", options: [{ key: "A", label: "A" }, { key: "B", label: "B" }] },
        { key: "tagi", label: "Tagi", type: "multi", required: false, help: "", options: [{ key: "x", label: "x" }, { key: "y", label: "y" }] },
        { key: "zgoda", label: "Zgoda", type: "boolean", required: false, help: "", options: [] },
      ],
    },
  ],
};

describe("model formularza", () => {
  it("klucze powstają z etykiet (bez ogonków, unikalne) i nie zmieniają się przy zmianie etykiety", () => {
    expect(slugify("Kwota zł")).toBe("kwota_zl");
    expect(slugify("2 strony")).toBe("pole_2_strony");
    expect(uniqueKey(FORM, "Kwota")).toBe("kwota_2");
    const changed = updateField(FORM, { s: 0, f: 0 }, { label: "Inna" });
    expect(changed.sections[0]?.fields[0]?.key).toBe("kwota");
  });

  it("wstawia, przenosi i duplikuje pola", () => {
    const withText = insertField(FORM, 0, 1, newField(FORM, "text", "Uwagi"));
    expect(withText.sections[0]?.fields.map((f) => f.key)).toEqual(["kwota", "uwagi", "typ", "tagi", "zgoda"]);
    const moved = moveField(withText, { s: 0, f: 1 }, { s: 0, f: 5 });
    expect(moved.sections[0]?.fields.map((f) => f.key)).toEqual(["kwota", "typ", "tagi", "zgoda", "uwagi"]);
    const copy = duplicateField(FORM, { s: 0, f: 0 }, "(kopia)");
    expect(copy.sections[0]?.fields[1]).toMatchObject({ label: "Kwota (kopia)", key: "kwota_kopia" });
  });

  it("wykrywa problemy i czyści opcje przed zapisem", () => {
    const bad = updateField(updateField(FORM, { s: 0, f: 0 }, { label: " " }), { s: 0, f: 1 }, { options: [{ key: "", label: "A" }, { key: "", label: " " }, { key: "", label: "A" }] });
    expect(problems(bad).map((p) => p.code)).toEqual(["label", "duplicate_options"]);
    expect(cleanForm(updateField(FORM, { s: 0, f: 1 }, { options: [{ key: "", label: "A" }, { key: "", label: " " }, { key: "", label: "B " }] })).sections[0]?.fields[1]?.options).toEqual([{ key: "a", label: "A" }, { key: "b", label: "B" }]);
    expect(problems(updateField(FORM, { s: 0, f: 1 }, { options: [{ key: "", label: "" }, { key: "", label: "" }] })).map((p) => p.code)).toEqual(["options"]);
  });

  it("nowe pola dostają klucz z ostatecznej etykiety, zapisane zachowują stary", () => {
    const added = insertField(FORM, 0, 4, newField(FORM, "text", "Nowe pole"));
    const renamed = updateField(updateField(added, { s: 0, f: 4 }, { label: "Numer zamówienia" }), { s: 0, f: 0 }, { label: "Kwota brutto" });
    const saved = new Set(["kwota", "typ", "tagi", "zgoda"]);
    expect(cleanForm(renamed, saved).sections[0]?.fields.map((f) => f.key)).toEqual(["kwota", "typ", "tagi", "zgoda", "numer_zamowienia"]);
  });

  it("wartości początkowe: tak/nie = nie, wielokrotny wybór = pusta lista", () => {
    expect(initialValues(FORM)).toEqual({ kwota: "", typ: "", tagi: [], zgoda: false });
  });
});

function Harness({ initial = emptyForm(), review, mode }: { initial?: Form; review?: ComponentProps<typeof FormBuilder>["review"]; mode?: "form" | "params" }) {
  const [form, setForm] = useState(initial);
  return (
    <>
      <FormBuilder form={form} onChange={setForm} review={review} mode={mode} />
      <button type="button" onClick={() => setForm(setReadOnly(form, true))}>
        test: tylko do odczytu
      </button>
      <output data-testid="json">{JSON.stringify(form)}</output>
    </>
  );
}
const current = (): Form => JSON.parse(screen.getByTestId("json").textContent ?? "{}") as Form;

describe("Kreator formularza", () => {
  it("klik w paletę dodaje pole i zaznacza je; użytkownik wpisuje tylko etykietę", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Dodaj pole: Liczba" }));
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    const label = screen.getByLabelText(/Etykieta/);
    await user.clear(label);
    await user.type(label, "Kwota brutto");
    const field = current().sections[0]?.fields[0];
    expect(field).toMatchObject({ label: "Kwota brutto", type: "number", key: "nowe_pole" });
    expect(screen.queryByLabelText(/klucz|nazwa API|zmienna/i)).toBeNull();
  });

  it("opcje wyboru: lista w widoku zwykłym, klucz ze sluga etykiety, dodawanie, usuwanie i przeciąganie", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Dodaj pole: Wybór jednej opcji" }));
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    const dialog = within(screen.getByRole("dialog"));
    // nagłówek okna pokazuje rodzaj pola, a widok zaawansowany jest wyłączony
    expect(dialog.getByText("Wybór jednej opcji")).toBeInTheDocument();
    expect(dialog.getByRole("switch", { name: "Zaawansowany" })).toHaveAttribute("aria-checked", "false");
    expect(screen.queryByRole("switch", { name: "Techniczny" })).toBeNull();
    await user.type(dialog.getByLabelText("Opcja 1"), "Duży klient");
    await user.type(dialog.getByLabelText("Opcja 2"), "Mały");
    await user.click(dialog.getByRole("button", { name: "Dodaj opcję" }));
    expect(dialog.getByLabelText("Opcja 3")).toBeInTheDocument();
    await user.click(dialog.getByRole("button", { name: "Usuń opcję 3" }));
    expect(current().sections[0]?.fields[0]?.options).toEqual([{ key: "duzy_klient", label: "Duży klient" }, { key: "maly", label: "Mały" }]);
    expect(dialog.queryByLabelText("Klucz opcji 1")).toBeNull(); // klucz tylko w widoku zaawansowanym
    // kolejność przeciąganiem
    fireEvent.dragStart(dialog.getByRole("button", { name: "Przenieś opcję 2" }));
    fireEvent.dragOver(document.querySelector('[data-option="0"]') as Element);
    fireEvent.drop(document.querySelector('[data-option="0"]') as Element);
    expect(current().sections[0]?.fields[0]?.options.map((o) => o.key)).toEqual(["maly", "duzy_klient"]);
    // pole wyboru bez opcji: brak komunikatu „Najpierw dodaj opcje”, opcję dodaje się w tym samym oknie
    expect(screen.queryByText(/Najpierw dodaj opcje/)).toBeNull();
  });

  it("opcje wyboru w widoku zaawansowanym: klucz edytowalny, kontrola unikalności, ostrzeżenie przy zapisanej opcji", async () => {
    const user = userEvent.setup();
    const saved: Form = { sections: [{ title: "", fields: [{ ...FORM.sections[0]!.fields[1]!, options: [{ key: "a", label: "Alfa" }, { key: "b", label: "Beta" }] }] }] };
    render(<Harness initial={saved} />);
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    const dialog = within(screen.getByRole("dialog"));
    // zapisany klucz zostaje przy zmianie etykiety
    await user.type(dialog.getByLabelText("Opcja 1"), "2");
    expect(current().sections[0]?.fields[0]?.options[0]).toEqual({ key: "a", label: "Alfa2" });
    await user.click(dialog.getByRole("switch", { name: "Zaawansowany" }));
    const key = dialog.getByLabelText("Klucz opcji 2");
    await user.clear(key);
    await user.type(key, "a");
    expect(dialog.getByText("Ten klucz ma już inna opcja.")).toBeInTheDocument();
    await user.type(key, "x");
    expect(dialog.queryByText("Ten klucz ma już inna opcja.")).toBeNull();
    expect(current().sections[0]?.fields[0]?.options[1]).toEqual({ key: "ax", label: "Beta" });
    expect(dialog.getByText(/Zapisane opcje b zniknęły/)).toBeInTheDocument();
  });

  it("parametry wejściowe procesu: paleta tylko z polami danych i sekcją", () => {
    render(<Harness mode="params" />);
    const palette = screen.getByRole("navigation", { name: "Pola" });
    expect(within(palette).getByRole("region", { name: "Podstawowe" })).toBeInTheDocument();
    for (const group of ["Wybór", "Układ", "Wynik"]) expect(within(palette).queryByRole("region", { name: group })).toBeNull();
    expect(within(palette).getByRole("button", { name: "Dodaj sekcję" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Przenieś sekcję/ })).toBeInTheDocument();
    cleanup();
    render(<Harness />);
    expect(within(screen.getByRole("navigation", { name: "Pola" })).getByRole("region", { name: "Wybór" })).toBeInTheDocument();
    const layout = within(screen.getByRole("navigation", { name: "Pola" })).getByRole("region", { name: "Układ" });
    expect(within(layout).getByRole("button", { name: "Dodaj sekcję" })).toBeInTheDocument();
  });

  it("sekcja z palety przeciągnięta przed pierwszą sekcję, przeciąganie sekcji zmienia kolejność", () => {
    render(<Harness initial={{ sections: [{ title: "A", fields: [] }, { title: "B", fields: [] }] }} />);
    fireEvent.dragStart(document.querySelector('[data-palette="section"]') as HTMLElement);
    fireEvent.drop(document.querySelectorAll("[data-dropzone]")[0] as Element);
    expect(current().sections.map((s) => s.title)).toEqual(["", "A", "B"]);
    fireEvent.dragStart(screen.getByRole("button", { name: "Przenieś sekcję 3" }));
    fireEvent.drop(document.querySelectorAll("[data-dropzone]")[0] as Element);
    expect(current().sections.map((s) => s.title)).toEqual(["B", "", "A"]);
  });

  it("opis dla AI „jak ma wyglądać” i stała wartość wykluczają się", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} review={{ steps: [] }} />);
    await user.click(screen.getByRole("button", { name: /^Typ/ }));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByRole("radio", { name: "Stała wartość" })).toBeInTheDocument();
    await user.type(dialog.getByLabelText("Opisz, jak ma wyglądać ten element"), "kwota brutto");
    expect(dialog.queryByRole("radio", { name: "Stała wartość" })).toBeNull();
    await user.clear(dialog.getByLabelText("Opisz, jak ma wyglądać ten element"));
    await user.click(dialog.getByRole("radio", { name: "Stała wartość" }));
    expect(dialog.queryByLabelText("Opisz, jak ma wyglądać ten element")).toBeNull();
  });

  it("proste pole nie ma opisu dla AI", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} />);
    await user.click(screen.getByRole("button", { name: /^Kwota/ }));
    expect(within(screen.getByRole("dialog")).queryByLabelText("Opisz, jak ma wyglądać ten element")).toBeNull();
  });

  it("przeciągnięcie z palety na linię upuszczenia wstawia pole w to miejsce", () => {
    render(<Harness initial={FORM} />);
    const item = document.querySelector('[data-palette="date"]') as HTMLElement;
    fireEvent.dragStart(item);
    const zones = document.querySelectorAll("[data-dropzone]");
    fireEvent.drop(zones[1] as Element); // przed drugim polem
    expect(current().sections[0]?.fields.map((f) => f.type)).toEqual(["number", "date", "choice", "multi", "boolean"]);
  });

  it("przeciągnięcie pola zmienia kolejność", () => {
    render(<Harness initial={FORM} />);
    fireEvent.dragStart(document.querySelector('[data-field="kwota"]') as HTMLElement);
    fireEvent.drop(document.querySelectorAll("[data-dropzone]")[2] as Element); // przed „Tagi”
    expect(current().sections[0]?.fields.map((f) => f.key)).toEqual(["typ", "kwota", "tagi", "zgoda"]);
  });

  it("upuszczenie w kolumnie ostatniego wiersza dopełnia puste komórki odstępami", () => {
    render(<Harness initial={{ sections: [{ title: "", columns: 2, fields: FORM.sections[0]!.fields.slice(0, 1) }] }} />);
    fireEvent.dragStart(document.querySelector('[data-field="kwota"]') as HTMLElement);
    const zones = document.querySelectorAll("[data-dropzone]");
    fireEvent.drop(zones[zones.length - 1] as Element); // prawa kolumna kolejnego wiersza
    const fields = current().sections[0]?.fields ?? [];
    expect(fields.map((f) => f.type === "spacer" ? "spacer" : f.key)).toEqual(["spacer", "kwota"]);
  });

  it("sekcje: dodanie i usunięcie; podgląd pokazuje formularz do wypełnienia", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} />);
    await user.click(screen.getByRole("button", { name: "Dodaj sekcję" }));
    expect(current().sections).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Usuń sekcję" }));
    expect(current().sections).toHaveLength(1);
    await user.click(screen.getByRole("radio", { name: "Podgląd" }));
    const fill = screen.getByRole("group", { name: "Formularz do wypełnienia" });
    expect(within(fill).getByLabelText(/Kwota/)).toBeInTheDocument();
  });
});

describe("Kreator formularza — sekcje, kolumny, podgląd", () => {
  it("nazwę sekcji zmienia się w miejscu, a dodanie sekcji nie wymaga zaznaczania", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} />);
    const title = screen.getByLabelText("Nazwa sekcji 1");
    await user.clear(title);
    await user.type(title, "Klient");
    expect(current().sections[0]?.title).toBe("Klient");
    await user.click(screen.getByRole("button", { name: "Dodaj sekcję" }));
    expect(current().sections).toHaveLength(2);
  });

  it("usunięcie sekcji z polami wymaga potwierdzenia, pustej — nie", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} />);
    await user.click(screen.getByRole("button", { name: "Dodaj sekcję" })); // zaznaczona pusta sekcja
    await user.click(screen.getByRole("button", { name: "Usuń sekcję" }));
    expect(current().sections).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: /Ustawienia sekcji: Dane/ }));
    await user.click(screen.getByRole("button", { name: "Usuń sekcję" }));
    expect(current().sections).toHaveLength(1); // czeka na potwierdzenie
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    expect(current().sections[0]?.fields).toEqual([]);
  });

  it("kolumny sekcji: dodaj / usuń kolumnę przyciskami przy sekcji, kolejność pól bez zmian, granice 1–4", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} />);
    const add = screen.getByRole("button", { name: "Dodaj kolumnę w sekcji 1" });
    const remove = screen.getByRole("button", { name: "Usuń kolumnę w sekcji 1" });
    expect(screen.getByText("Kolumny: 2")).toBeInTheDocument();
    await user.click(add);
    await user.click(add);
    expect(current().sections[0]?.columns).toBe(4);
    expect(add).toBeDisabled(); // najwyżej cztery
    await user.click(remove);
    await user.click(remove);
    await user.click(remove);
    expect(current().sections[0]?.columns).toBe(1);
    expect(remove).toBeDisabled(); // co najmniej jedna
    expect(current().sections[0]?.fields.map((f) => f.key)).toEqual(["kwota", "typ", "tagi", "zgoda"]);
    const { container } = render(<FormFill form={current()} values={initialValues(current())} onChange={() => undefined} label="F" />);
    expect(container.querySelector(".grid-cols-1")).not.toBeNull();
    await user.click(add);
    await user.click(add);
    await user.click(add);
    const wide = render(<FormFill form={current()} values={initialValues(current())} onChange={() => undefined} label="F" />);
    expect(wide.container.querySelector("[class~='lg:grid-cols-4']")).not.toBeNull();
  });

  it("blok podglądu: źródło z kroku i z danych zdarzenia wybiera się w podwidoku schematu, bez wpisywania ścieżek", async () => {
    const user = userEvent.setup();
    const opened: string[] = [];
    const sourcePicker = {
      describe: (f: FormField) => (f.source === "step" && f.step ? `Analiza > ${f.part}` : "Nie wybrano"),
      render: ({ field, onPick }: { field: FormField; onPick: (patch: Partial<FormField>) => void }) => {
        opened.push(field.key);
        return (
          <button type="button" onClick={() => onPick({ source: "step", step: "analiza", part: "link" })}>
            atrapa wyboru
          </button>
        );
      },
    };
    render(<Harness initial={FORM} review={{ steps: [{ id: "analiza", title: "Analiza" }], processId: "p1", sourcePicker }} />);
    await user.click(screen.getByRole("button", { name: /Kwota/ }));
    await user.click(screen.getByRole("radio", { name: "Z kroku procesu" }));
    // regresja pkt 6: zmiana zakładki (klik albo strzałki po fokusie) nie otwiera wyboru sama
    expect(screen.queryByRole("button", { name: "atrapa wyboru" })).toBeNull();
    await user.keyboard("{ArrowRight}");
    await user.keyboard("{ArrowLeft}");
    expect(screen.queryByRole("button", { name: "atrapa wyboru" })).toBeNull();
    expect(opened).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Skąd wziąć wartość: Kwota" }));
    await user.click(screen.getByRole("button", { name: "atrapa wyboru" }));
    expect(opened).toContain("kwota");
    expect(current().sections[0]?.fields[0]).toMatchObject({ source: "step", step: "analiza", part: "link", ai: false });
    expect(screen.getByRole("button", { name: "Skąd wziąć wartość: Kwota" })).toHaveTextContent("Analiza > link");
    expect(screen.queryByLabelText(/ścieżk|path|json|wyrażeni/i)).toBeNull();
    expect(screen.queryByRole("radio", { name: "Link z kroku" })).toBeNull();
    await user.click(screen.getByRole("radio", { name: "Dane zdarzenia" }));
    expect(screen.getByRole("button", { name: "Skąd wziąć wartość: Kwota" })).toBeInTheDocument();
    expect(screen.queryByLabelText(/Ścieżka w danych/)).toBeNull();
  });

  it("widok „Źródła”: podgląd na całą szerokość, klik w pole otwiera panel obok, przełączanie pól bez zamykania", async () => {
    const user = userEvent.setup();
    const sourcePicker = {
      describe: (f: FormField) => (f.source === "step" ? `Analiza > ${f.part}` : "Nie wybrano"),
      render: () => null,
    };
    const initial: Form = { sections: [{ title: "Dane", fields: [{ ...FORM.sections[0]!.fields[0]!, source: "step", step: "analiza", part: "summary" }, ...FORM.sections[0]!.fields.slice(1)] }] };
    render(<Harness initial={initial} review={{ steps: [{ id: "analiza", title: "Analiza" }], processId: "p1", sourcePicker }} />);
    await user.click(screen.getByRole("radio", { name: "Źródła" }));
    // bez palety, podgląd z opisem źródła każdego pola
    expect(screen.queryByRole("navigation", { name: "Pola" })).toBeNull();
    const preview = screen.getByRole("group", { name: "Źródła pól formularza" });
    expect(within(preview).getByRole("button", { name: /Kwota/ })).toHaveTextContent("Analiza > summary");
    expect(within(preview).getByRole("button", { name: /Typ/ })).toHaveTextContent("Wpisze człowiek");
    expect(screen.queryByRole("region", { name: /Źródło pola/ })).toBeNull();
    await user.click(within(preview).getByRole("button", { name: /Kwota/ }));
    expect(screen.getByRole("region", { name: "Źródło pola Kwota" })).toBeInTheDocument();
    expect(within(preview).getByRole("button", { name: /Kwota/ })).toHaveAttribute("aria-pressed", "true");
    // przełączenie pola bez zamykania panelu, zmiana źródła zapisuje się w polu
    await user.click(within(preview).getByRole("button", { name: /Typ/ }));
    const panel = screen.getByRole("region", { name: "Źródło pola Typ" });
    await user.click(within(panel).getByRole("radio", { name: "AI wybierze" }));
    expect(current().sections[0]?.fields[1]).toMatchObject({ ai: true });
    await user.click(screen.getByRole("button", { name: "Zamknij wybór źródła" }));
    expect(screen.queryByRole("region", { name: /Źródło pola/ })).toBeNull();
  });

  it("zakładka „AI wybierze” ma wieloliniową wskazówkę i ustawia ai=true", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} review={{ steps: [] }} />);
    await user.click(screen.getByRole("button", { name: /Kwota/ }));
    await user.click(screen.getByRole("radio", { name: "AI wybierze" }));
    const hint = screen.getByRole("textbox", { name: /Wskazówka dla AI/ });
    expect(hint).toHaveAttribute("contenteditable");
    await user.type(hint, "Weź kwotę z faktury");
    expect(current().sections[0]?.fields[0]).toMatchObject({ ai: true, prompt: "Weź kwotę z faktury" });
    await user.click(screen.getByRole("radio", { name: "Wpisze człowiek" }));
    expect(current().sections[0]?.fields[0]?.ai).toBe(false);
  });

});

describe("Kreator: ustawienia pola i tryb tylko do odczytu", () => {
  it("ikona ołówka (i etykieta) otwiera ustawienia w oknie, Esc je zamyka", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} review={{ steps: [] }} />);
    expect(screen.queryByLabelText(/Etykieta/)).toBeNull();
    const row = document.querySelector('[data-field="kwota"]') as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Edytuj pole" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText(/Etykieta/)).toHaveValue("Kwota");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    await user.click(within(row).getByRole("button", { name: /Kwota/ }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("ikona Duplikuj na elemencie wstawia kopię z nowym kluczem zaraz po oryginale", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} />);
    const row = document.querySelector('[data-field="kwota"]') as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Duplikuj" }));
    expect(current().sections[0]?.fields.map((f) => f.key)).toEqual(["kwota", "kwota_kopia", "typ", "tagi", "zgoda"]);
    await user.click(within(row).getByRole("button", { name: "Edytuj pole" }));
    expect(within(await screen.findByRole("dialog")).queryByRole("button", { name: "Duplikuj" })).toBeNull();
  });

  it("kłódka na elemencie ustawia editable (tylko do odczytu na poziomie pola)", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} review={{ steps: [] }} />);
    const row = document.querySelector('[data-field="kwota"]') as HTMLElement;
    const lock = within(row).getByRole("button", { name: "Zablokuj do odczytu" });
    expect(lock).toHaveAttribute("aria-pressed", "false");
    await user.click(lock);
    expect(current().sections[0]?.fields[0]?.editable).toBe(false);
    expect(lock).toHaveAttribute("aria-pressed", "true");
    await user.click(lock);
    expect(current().sections[0]?.fields[0]?.editable).toBe(true);
  });

  it("tryb tylko do odczytu wyłącza „można zmienić” i „wymagane” w polach, bez możliwości zmiany przez człowieka", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} review={{ steps: [{ id: "analiza", title: "Analiza" }] }} />);
    await user.click(screen.getByRole("button", { name: /Kwota/ }));
    await user.click(screen.getByRole("radio", { name: "Z kroku procesu" }));
    expect(screen.getByRole("switch", { name: /może zmienić wartość/i })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "test: tylko do odczytu" }));
    expect(current().read_only).toBe(true);
    expect(current().sections[0]?.fields[0]).toMatchObject({ editable: false, required: false });
    await user.click(screen.getByRole("button", { name: /Kwota/ }));
    expect(screen.queryByRole("switch", { name: /może zmienić wartość/i })).toBeNull();
    expect(screen.queryByRole("switch", { name: /Wymagane/i })).toBeNull();
  });

  it("tylko do odczytu: bez „Wpisze człowiek”, pole bez źródła to problem, nowe pole bierze dane z kroku", async () => {
    const user = userEvent.setup();
    const ro: Form = { ...FORM, read_only: true };
    // stary zapis: pole „Kwota” wpisywane przez człowieka w formularzu tylko do odczytu
    expect(problems(ro).filter((p) => p.code === "no_source").map((p) => p.pos)).toContainEqual({ s: 0, f: 0 });
    expect(newField(ro, "text", "Nowe")).toMatchObject({ source: "step", editable: false, required: false });
    expect(newField(FORM, "text", "Nowe").source).toBeUndefined();
    expect(problems({ ...ro, sections: [{ title: "", fields: [{ ...FORM.sections[0]!.fields[0]!, ai: true }] }] })).toEqual([]);
    render(<Harness initial={ro} review={{ steps: [{ id: "analiza", title: "Analiza" }] }} />);
    await user.click(screen.getByRole("button", { name: /Kwota/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Pole w formularzu tylko do odczytu musi mieć źródło danych.")).toBeInTheDocument();
    expect(within(dialog).queryByRole("radio", { name: "Wpisze człowiek" })).toBeNull();
    await user.click(within(dialog).getByRole("radio", { name: "Z kroku procesu" }));
    expect(within(dialog).queryByText("Pole w formularzu tylko do odczytu musi mieć źródło danych.")).toBeNull();
  });
});

const TABLE: Form = {
  sections: [{ title: "", fields: [{ key: "kursy", label: "Kursy", type: "table", required: false, help: "", options: [], select: "none", columns: [{ key: "waluta", label: "Waluta" }, { key: "kurs", label: "Kurs" }] }] }],
};

describe("Pole Tabela: wygląd i ustawienia", () => {
  it("ustawienia mają osobne bloki bez podglądu; nowa kolumna dostaje własny wiersz ustawień", async () => {
    const user = userEvent.setup();
    render(<Harness initial={TABLE} />);
    await user.click(screen.getByRole("button", { name: /Kursy/ }));
    for (const name of ["Kolumny", "Wygląd", "Wybór wierszy"]) expect(screen.getByRole("region", { name })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Podgląd" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Dodaj kolumnę" }));
    expect(current().sections[0]?.fields[0]?.columns).toHaveLength(3);
    expect(screen.getByLabelText("Kolumna 3")).toHaveValue("Kolumna 3");
  });

  it("kolumna: format, wyrównanie, szerokość i kolejność zapisują się w definicji", async () => {
    const user = userEvent.setup();
    render(<Harness initial={TABLE} />);
    await user.click(screen.getByRole("button", { name: /Kursy/ }));
    const format = within(screen.getByRole("radiogroup", { name: "Format kolumny 2" })).getByRole("radio", { name: "Liczba" });
    expect(format).toHaveAttribute("title", "Liczba");
    expect(format).toHaveTextContent("");
    await user.click(format);
    await user.click(within(screen.getByRole("radiogroup", { name: "Szerokość kolumny 2" })).getByRole("radio", { name: "Wąska" }));
    expect(current().sections[0]?.fields[0]?.columns?.[1]).toMatchObject({ label: "Kurs", format: "number", align: "right", width: "narrow" });
    await user.click(within(screen.getByRole("radiogroup", { name: "Wyrównanie kolumny 2" })).getByRole("radio", { name: "Środek" }));
    expect(current().sections[0]?.fields[0]?.columns?.[1]?.align).toBe("center");
    await user.click(screen.getByRole("button", { name: "Przesuń kolumnę 2 w górę" }));
    expect(current().sections[0]?.fields[0]?.columns?.map((c) => c.label)).toEqual(["Kurs", "Waluta"]);
    expect(screen.getByRole("button", { name: "Przesuń kolumnę 1 w górę" })).toBeDisabled();
  });

  it("wygląd tabeli: nagłówek, paski i zagęszczenie przełącza się osobno", async () => {
    const user = userEvent.setup();
    render(<Harness initial={TABLE} />);
    await user.click(screen.getByRole("button", { name: /Kursy/ }));
    await user.click(screen.getByRole("switch", { name: "Nagłówek kolumn" }));
    await user.click(screen.getByRole("switch", { name: "Zagęszczone wiersze" }));
    expect(current().sections[0]?.fields[0]).toMatchObject({ show_header: false, compact: true });
  });

  it("wynik: nagłówek kolumn, formaty (liczba, data, link, plakietka) i wyrównanie", () => {
    const form: Form = {
      sections: [{ title: "", fields: [{ key: "t", label: "Zadania", type: "table", required: false, help: "", options: [], select: "none", columns: [
        { key: "nr", label: "Numer", format: "number", align: "right" },
        { key: "dzien", label: "Dzień", format: "date" },
        { key: "adres", label: "Adres", format: "link" },
        { key: "stan", label: "Stan", format: "badge" },
      ] }] }],
    };
    const rows = [{ nr: "12,5", dzien: "2026-11-24", adres: "https://example.com/a", stan: "Gotowe" }];
    render(<FormFill form={form} values={{ t: { rows, selected: [] } }} onChange={() => undefined} label="F" readOnly />);
    expect(screen.getByText("Numer")).toHaveClass("text-right");
    expect(screen.getByText("24.11.2026")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "example.com/a" })).toHaveAttribute("href", "https://example.com/a");
    expect(screen.getByText("Gotowe")).toHaveClass("rounded-full");
  });

  it("stała tabela: wiersze wpisuje się jako krotki, a nowa kolumna dostaje stały klucz od razu", async () => {
    const user = userEvent.setup();
    render(<Harness initial={TABLE} review={{ steps: [] }} />);
    await user.click(screen.getByRole("button", { name: /Kursy/ }));
    await user.click(screen.getByRole("radio", { name: "Stała wartość" }));
    await user.click(screen.getByRole("button", { name: "Dodaj wiersz" }));
    await user.type(screen.getByLabelText("Wiersz 1: Waluta"), "USD");
    await user.type(screen.getByLabelText("Wiersz 1: Kurs"), "3,98");
    await user.click(screen.getByRole("button", { name: "Dodaj wiersz" }));
    await user.type(screen.getByLabelText("Wiersz 2: Waluta"), "EUR");
    expect(current().sections[0]?.fields[0]).toMatchObject({ source: "const", rows: [{ waluta: "USD", kurs: "3,98" }, { waluta: "EUR", kurs: "" }] });
    await user.click(screen.getByRole("button", { name: "Usuń wiersz 1" }));
    expect(current().sections[0]?.fields[0]?.rows).toEqual([{ waluta: "EUR", kurs: "" }]);
    // nowa kolumna ma klucz od razu, więc wiersze mają do czego się odwołać
    await user.click(screen.getByRole("button", { name: "Dodaj kolumnę" }));
    expect(current().sections[0]?.fields[0]?.columns?.[2]?.key).toBe("kolumna_3");
  });

  it("stała tabela pokazuje wpisane wiersze w podglądzie i w wypełnianiu", () => {
    const form: Form = { read_only: true, sections: [{ title: "", fields: [{ ...TABLE.sections[0]!.fields[0]!, source: "const", rows: [{ waluta: "USD", kurs: "3,98" }] }] }] };
    render(<FormFill form={form} values={initialValues(form)} onChange={() => undefined} label="F" readOnly />);
    expect(screen.getByText("USD")).toBeInTheDocument();
  });

  it("show_header=false ukrywa nagłówek kolumn", () => {
    const form: Form = { sections: [{ title: "", fields: [{ ...TABLE.sections[0]!.fields[0]!, show_header: false }] }] };
    render(<FormFill form={form} values={{ kursy: { rows: [{ waluta: "USD", kurs: "4" }], selected: [] } }} onChange={() => undefined} label="F" readOnly />);
    expect(screen.queryByText("Waluta", { selector: "span.truncate" })).toBeNull();
    expect(screen.getByText("USD")).toBeInTheDocument();
  });
});

describe("Tryb tylko do odczytu", () => {
  it("pokazuje wartości jako tekst, brak danych jako „—”, a pole bez pewności zostaje do wypełnienia", () => {
    const form: Form = { read_only: true, sections: [{ title: "", fields: [
      { key: "a", label: "Kwota", type: "number", required: true, help: "", options: [] },
      { key: "b", label: "Opis", type: "text", required: false, help: "", options: [] },
      { key: "c", label: "Decyzja", type: "text", required: true, help: "", options: [] },
    ] }] };
    render(<FormFill form={form} values={{ a: 12 }} onChange={() => undefined} label="F" readOnly undecided={["c"]} decisionLabel="Wymaga decyzji" />);
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(1);
    expect(screen.queryByLabelText(/Kwota/)).toBeNull();
    expect(screen.getByLabelText(/Decyzja/)).toBeInTheDocument();
    expect(screen.getByText("Wymaga decyzji")).toBeInTheDocument();
  });
});

describe("Wypełnianie formularza", () => {
  it("zbiera wartości po kluczach i pokazuje błędy przy polach", async () => {
    const user = userEvent.setup();
    function Fill() {
      const [values, setValues] = useState(initialValues(FORM));
      return (
        <>
          <FormFill form={FORM} values={values} onChange={setValues} errors={{ kwota: "Podaj liczbę." }} label="Formularz" />
          <output data-testid="v">{JSON.stringify(values)}</output>
        </>
      );
    }
    render(<Fill />);
    await user.type(screen.getByLabelText(/Kwota/), "12");
    await user.click(screen.getByRole("radio", { name: "B" }));
    await user.click(screen.getByRole("checkbox", { name: "y" }));
    await user.click(screen.getByRole("switch", { name: "Zgoda" }));
    expect(JSON.parse(screen.getByTestId("v").textContent ?? "{}")).toEqual({ kwota: "12", typ: "B", tagi: ["y"], zgoda: true });
    expect(screen.getByText("Podaj liczbę.")).toBeInTheDocument();
  });
});

describe("pola układu: pusta linia i tekst informacyjny", () => {
  const LAYOUT: Form = {
    sections: [
      {
        title: "",
        columns: 2,
        fields: [
          { key: "wstep", label: "Wstęp", type: "info", required: false, help: "", options: [], value: "Sprawdź **dane**" },
          { key: "linia", label: "", type: "spacer", required: false, help: "", options: [] },
          { key: "imie", label: "Imię", type: "text", required: true, help: "", options: [] },
        ],
      },
    ],
  };

  it("nie mają wartości początkowej ani problemu z pustą etykietą linii", () => {
    expect(initialValues(LAYOUT)).toEqual({ imie: "" });
    expect(problems(LAYOUT)).toEqual([]);
    const spacer = newField(LAYOUT, "spacer", "Pole");
    expect(spacer).toMatchObject({ label: "", required: false });
  });

  it("FormFill: tekst jako Markdown, linia jako pusta komórka, jedno pole wejściowe", () => {
    render(<FormFill form={LAYOUT} values={{ imie: "" }} onChange={() => {}} label="Formularz" />);
    expect(screen.getByText("dane").tagName).toBe("STRONG");
    expect(screen.getAllByRole("textbox")).toHaveLength(1);
  });
});

describe("pole „Tabela”", () => {
  const TABLE: Form = {
    sections: [
      {
        title: "",
        columns: 1,
        fields: [{ key: "zadania", label: "Zadania", type: "table", required: true, help: "", options: [], source: "step", step: "zbierz", part: "table", select: "one", columns: [{ key: "klucz", label: "Klucz" }, { key: "tytul", label: "Tytuł" }] }],
      },
    ],
  };
  const ROWS = [{ klucz: "KEY-1", tytul: "Pierwsze" }, { klucz: "KEY-2", tytul: "Drugie" }];

  it("wiersze z danych zadania, zaznaczanie jednego (radio), wysyłka numerów wierszy", async () => {
    const user = userEvent.setup();
    let values = withPrefill(TABLE, { zadania: ROWS });
    const { rerender } = render(<FormFill form={TABLE} values={values} onChange={(v) => (values = v)} label="Formularz" />);
    const rows = screen.getAllByRole("radio");
    expect(rows).toHaveLength(2);
    await user.click(rows[1]!);
    rerender(<FormFill form={TABLE} values={values} onChange={(v) => (values = v)} label="Formularz" />);
    expect(screen.getAllByRole("radio")[1]).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getAllByRole("radio")[0]!);
    expect((values.zadania as { selected: number[] }).selected).toEqual([0]);
    expect(toPayload(TABLE, values)).toEqual({ zadania: [0] });
  });

  it("wybór wielu wierszy używa pól wyboru, a „bez wyboru” tylko pokazuje wiersze", async () => {
    const user = userEvent.setup();
    const many: Form = { sections: [{ ...TABLE.sections[0]!, fields: [{ ...TABLE.sections[0]!.fields[0]!, select: "many" }] }] };
    let values = withPrefill(many, { zadania: ROWS });
    const { rerender } = render(<FormFill form={many} values={values} onChange={(v) => (values = v)} label="F" />);
    await user.click(screen.getAllByRole("checkbox")[0]!);
    rerender(<FormFill form={many} values={values} onChange={(v) => (values = v)} label="F" />);
    await user.click(screen.getAllByRole("checkbox")[1]!);
    expect(toPayload(many, values)).toEqual({ zadania: [0, 1] });
    const none: Form = { sections: [{ ...TABLE.sections[0]!, fields: [{ ...TABLE.sections[0]!.fields[0]!, select: "none" }] }] };
    render(<FormFill form={none} values={withPrefill(none, { zadania: ROWS })} onChange={() => {}} label="G" />);
    expect(screen.getAllByText("KEY-1").length).toBeGreaterThan(0);
  });

  it("nowe pole tabeli ma kolumnę i bierze dane z kroku; bez kolumn i bez kroku zgłasza problem", () => {
    const field = newField(emptyForm(), "table", "Zadania", "Kolumna 1");
    expect(field).toMatchObject({ type: "table", select: "one", source: "step", part: "table", columns: [{ key: "kolumna_1", label: "Kolumna 1" }] });
    const bad = { sections: [{ title: "", fields: [{ ...field, source: "manual" as const, columns: [] }] }] };
    expect(problems(bad).map((p) => p.code)).toEqual(["columns"]);
  });
});

describe("Faza C: ustawienia per rodzaj pola", () => {
  // ustawienia ręczne są w widoku zaawansowanym pola (przełącznik w nagłówku okna pola)
  const open = async (user: ReturnType<typeof userEvent.setup>, name: RegExp) => {
    await user.click(screen.getByRole("button", { name }));
    const dialog = within(await screen.findByRole("dialog"));
    const advanced = dialog.getByRole("switch", { name: "Zaawansowany" });
    if (advanced.getAttribute("aria-checked") !== "true") await user.click(advanced);
    return dialog;
  };

  it("liczba: zakres, krok i jednostka zapisują się, a odwrócony zakres daje ostrzeżenie", async () => {
    const user = userEvent.setup();
    render(<Harness initial={FORM} />);
    const dialog = await open(user, /Kwota/);
    await user.type(dialog.getByLabelText("Najmniej"), "10");
    await user.type(dialog.getByLabelText("Najwięcej"), "5");
    await user.type(dialog.getByLabelText("Jednostka"), "zł");
    expect(current().sections[0]?.fields[0]).toMatchObject({ min: 10, max: 5, unit: "zł" });
    expect(dialog.getByRole("alert")).toHaveTextContent("Najmniejsza wartość");
  });

  it("data: format zmienia typ pola i czyści zakres; wypełnianie dostaje właściwy input", async () => {
    const user = userEvent.setup();
    const form: Form = { sections: [{ title: "", fields: [{ key: "termin", label: "Termin", type: "date", required: false, help: "", options: [] }] }] };
    render(<Harness initial={form} />);
    const dialog = await open(user, /Termin/);
    await user.click(dialog.getByRole("radio", { name: "Data i godzina" }));
    expect(current().sections[0]?.fields[0]).toMatchObject({ date_format: "datetime", min_date: "", max_date: "" });
    const fill = render(<FormFill form={current()} values={initialValues(current())} onChange={() => undefined} label="F" />);
    expect(fill.container.querySelector('input[type="datetime-local"]')).not.toBeNull();
  });

  it("tekst: największa długość i wzorzec; pole do wypełnienia dostaje maxLength", async () => {
    const user = userEvent.setup();
    const form: Form = { sections: [{ title: "", fields: [{ key: "kod", label: "Kod", type: "text", required: false, help: "", options: [] }] }] };
    render(<Harness initial={form} />);
    const dialog = await open(user, /Kod/);
    await user.type(dialog.getByLabelText("Największa długość"), "8");
    await user.type(dialog.getByLabelText(/Wzorzec/), "^[[A-Z]+$");
    expect(current().sections[0]?.fields[0]).toMatchObject({ max_length: 8, pattern: "^[A-Z]+$" });
    const fill = render(<FormFill form={current()} values={initialValues(current())} onChange={() => undefined} label="F" />);
    expect(fill.container.querySelector("input[maxlength='8']")).not.toBeNull();
  });

  it("wybór: człowiek widzi etykiety, a w wartości ląduje klucz z etykiety", async () => {
    const user = userEvent.setup();
    const form: Form = { sections: [{ title: "", fields: [{ key: "prio", label: "Priorytet", type: "choice", required: true, help: "", options: [{ key: "", label: "Wysoki priorytet" }, { key: "niski", label: "Niski" }] }] }] };
    let values: Record<string, unknown> = {};
    render(<FormFill form={form} values={{ prio: "" }} onChange={(v) => (values = v)} label="F" />);
    await user.click(screen.getByRole("radio", { name: "Wysoki priorytet" }));
    expect(values).toEqual({ prio: "wysoki_priorytet" });
    render(<FormFill form={form} values={{ prio: "niski" }} onChange={() => undefined} label="G" readOnly />);
    expect(screen.getByText("Niski", { selector: "div" })).toBeInTheDocument();
  });

  it("stała wartość wyboru wybiera się z listy opcji, nie wpisuje", async () => {
    const user = userEvent.setup();
    const form: Form = { sections: [{ title: "", fields: [{ key: "prio", label: "Priorytet", type: "choice", required: true, help: "", options: [{ key: "", label: "Wysoki" }, { key: "", label: "Niski" }] }] }] };
    render(<Harness initial={form} review={{ steps: [] }} />);
    const dialog = await open(user, /Priorytet/);
    await user.click(dialog.getByRole("radio", { name: "Stała wartość" }));
    expect(dialog.queryByRole("textbox", { name: "Wartość" })).toBeNull();
    await user.click(dialog.getByRole("radio", { name: "Niski" }));
    expect(current().sections[0]?.fields[0]).toMatchObject({ source: "const", value: "niski" });
    expect(current().sections[0]?.fields[0]?.options.map((o) => o.key)).toEqual(["wysoki", "niski"]);
  });

  it("tekst informacyjny: edytor WYSIWYG dla treści statycznej albo wymaganie dla AI", async () => {
    const user = userEvent.setup();
    const form: Form = { sections: [{ title: "", fields: [{ key: "wstep", label: "Wstęp", type: "info", required: false, help: "", options: [], value: "Treść" }] }] };
    render(<Harness initial={form} review={{ steps: [] }} />);
    const dialog = await open(user, /Wstęp/);
    expect(dialog.getByRole("radio", { name: "Treść statyczna" })).toBeChecked();
    expect(dialog.getByRole("button", { name: /Pogrub|Bold/i })).toBeInTheDocument();
    await user.click(dialog.getByRole("radio", { name: "Wymaganie dla AI" }));
    await user.type(dialog.getByRole("textbox", { name: /Wymaganie dla AI:/ }), "Opisz wynik");
    expect(current().sections[0]?.fields[0]).toMatchObject({ ai: true, prompt: "Opisz wynik" });
  });
});

describe("ułożenie elementów w sekcji", () => {
  it("updateSection zapisuje ułożenie, a puste ustawienia to lewo i góra", () => {
    const next = updateSection(FORM, 0, { halign: "right", valign: "middle" });
    expect(next.sections[0]).toMatchObject({ halign: "right", valign: "middle" });
    expect(alignClass({})).toBe("text-left items-start");
  });

  it("FormFill: środek poziomo i na dole dodaje klasy ułożenia", () => {
    const form: Form = { sections: [{ title: "", columns: 2, halign: "center", valign: "bottom", fields: [{ key: "zgoda", label: "Zgoda", type: "boolean", required: false, help: "", options: [] }] }] };
    render(<FormFill form={form} values={{ zgoda: false }} onChange={() => undefined} label="Formularz" />);
    const grid = screen.getByRole("group", { name: "Formularz" }).querySelector("section > div");
    expect(grid?.className).toContain("text-center");
    expect(grid?.className).toContain("items-end");
  });
});
