// SPDX-License-Identifier: LicenseRef-ABPM
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormFill, initialValues, type Form, type Values } from "@/modules/forms";
import { applyTemplate, fitsOf, keptValues, rekey, templateValues } from "../model";
import { TemplateBar } from "../TemplateBar";
import { TemplatePage } from "../TemplatePage";

const field = (key: string, label: string, type: "text" | "number" | "choice", extra: object = {}) => ({ key, label, type, required: false, help: "", options: [], ...extra });
const FORM: Form = {
  sections: [{ title: "", fields: [field("klient", "Klient", "text"), field("kwota", "Kwota", "number"), field("rodzaj", "Rodzaj", "choice", { options: [{ key: "Zakup", label: "Zakup" }] })] }],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("przenoszenie danych szablonu", () => {
  it("wypełnia tylko pola o tym samym kluczu i rodzaju i pomija nieznaną opcję", () => {
    const template = {
      form: { sections: [{ title: "", fields: [field("klient", "Klient", "text"), field("kwota", "Kwota", "text"), field("rodzaj", "Rodzaj", "choice")] }] },
      values: { klient: "Atrapa", kwota: "10", rodzaj: "Zwrot" },
    };
    const before = { klient: "", kwota: 5, rodzaj: "" };
    expect(applyTemplate(FORM, before, template)).toEqual({ values: { klient: "Atrapa", kwota: 5, rodzaj: "" }, filled: 1 });
  });

  it("zbiera wpisane wartości, a nowe klucze idą za polem", () => {
    expect(templateValues(FORM, { klient: "A", kwota: "", rodzaj: "Zakup", obcy: 1 })).toEqual({ klient: "A", rodzaj: "Zakup" });
    expect(fitsOf(FORM)).toBe("klient:text,kwota:number,rodzaj:choice");
    const renamed: Form = { sections: [{ title: "", fields: [field("nabywca", "Nabywca", "text")] }] };
    expect(rekey({ sections: [{ title: "", fields: [field("klient", "Nabywca", "text")] }] }, renamed, { klient: "A" })).toEqual({ nabywca: "A" });
  });
});

describe("wartości a zmiany pól", () => {
  it("usunięte pole zabiera swoją wartość, a nieznana opcja nie idzie do zapisu", () => {
    const after: Form = { sections: [{ title: "", fields: [field("klient", "Klient", "text")] }] };
    expect(keptValues(FORM, after, { klient: "A", kwota: 5 })).toEqual({ klient: "A" });
    expect(templateValues(FORM, { rodzaj: "Zwrot" })).toEqual({});
  });
});

describe("nowy formularz", () => {
  it("stałą wartość pola wpisuje się w oknie pola i widać ją w danych", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <TemplatePage />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("button", { name: "Dodaj pole: Liczba" }));
    await user.click(screen.getByRole("button", { name: "Edytuj pole" }));
    await user.type(within(screen.getByRole("dialog")).getByLabelText("Stała wartość", { selector: "input" }), "12");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("tab", { name: "Wartości" }));
    expect(screen.getByDisplayValue("12")).toBeInTheDocument();
  });
});

function Task() {
  const [values, setValues] = useState<Values>(() => initialValues(FORM));
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        throw new Error("zadanie nie może się wysłać przy zapisie szablonu");
      }}
    >
      <TemplateBar form={FORM} values={values} onApply={setValues} />
      <FormFill form={FORM} values={values} onChange={setValues} label="Zadanie" />
    </form>
  );
}

const reply = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

describe("pasek szablonu przy zadaniu", () => {
  it("wypełnia formularz z wybranego szablonu i pozwala cofnąć", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/form-templates/t1")
          ? reply({ id: "t1", form: FORM, values: { klient: "Atrapa" } })
          : reply({ total: 1, items: [{ id: "t1", name: "Zakup biurowy", description: "", visibility: "private", field_count: 3, matches: 1 }] }),
      ),
    );
    const user = userEvent.setup();
    render(<Task />);
    await user.click(screen.getByRole("button", { name: "Szablon" }));
    await user.click(await screen.findByRole("button", { name: /Zakup biurowy/ }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Klient" })).toHaveValue("Atrapa"));
    await user.click(screen.getByRole("button", { name: "Cofnij" }));
    expect(screen.getByRole("textbox", { name: "Klient" })).toHaveValue("");
  });

  it("zapisuje bieżące dane jako szablon Enterem, bez wysyłania zadania", async () => {
    const fetch = vi.fn(async () => reply({ id: "t2" }));
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    render(<Task />);
    expect(screen.getByRole("button", { name: "Zapisz jako szablon" })).toBeDisabled();
    await user.type(screen.getByRole("textbox", { name: "Klient" }), "Atrapa");
    await user.click(screen.getByRole("button", { name: "Zapisz jako szablon" }));
    await user.type(screen.getByRole("textbox", { name: "Nazwa szablonu" }), "Mój{Enter}");
    await screen.findByText("Zapisano szablon „Mój”");
    const [, init] = fetch.mock.calls.at(-1) as unknown as [string, RequestInit];
    expect(JSON.parse(String(init.body))).toMatchObject({ name: "Mój", visibility: "private", values: { klient: "Atrapa" } });
  });
});
