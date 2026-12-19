// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { resetFieldCache } from "@/shared/fieldTranslations";
import { mockApi } from "@/test/utils";
import { FormFill } from "../FormFill";
import type { Form } from "../formModel";

const FORM: Form = {
  sections: [
    {
      title: "Dane",
      fields: [
        { key: "imie", label: "Imię", type: "text", required: false, help: "Pełne imię", options: [] },
        { key: "rodzaj", label: "Rodzaj", type: "choice", required: false, help: "", options: [{ key: "a", label: "Osoba" }, { key: "b", label: "Firma" }] },
      ],
    },
  ],
};

describe("etykiety formularza w innych językach", () => {
  beforeEach(() => resetFieldCache());

  it("pokazuje przetłumaczone etykiety, podpowiedzi i opcje, reszta zostaje oryginałem", async () => {
    mockApi({
      "POST /translations/fields/resolve": () => ({
        json: { "process:p1:in:f:imie:label": "First name", "process:p1:in:f:imie:help": "Full first name", "process:p1:in:f:rodzaj:o:a": "Person", "process:p1:in:s:0:title": "Data" },
      }),
    });
    render(<FormFill form={FORM} translateScope="process:p1:in" values={{}} onChange={() => undefined} label="Formularz" />);
    expect(await screen.findByLabelText("First name")).toBeInTheDocument();
    expect(screen.getByText("Full first name")).toBeInTheDocument();
    expect(screen.getByText("Data")).toBeInTheDocument();
    expect(screen.getByText("Person")).toBeInTheDocument();
    expect(screen.getByText("Firma")).toBeInTheDocument();
  });

  it("bez zakresu nie pyta o tłumaczenia", () => {
    const calls = mockApi({});
    render(<FormFill form={FORM} values={{}} onChange={() => undefined} label="Formularz" />);
    expect(screen.getByLabelText("Imię")).toBeInTheDocument();
    expect(calls.filter((c) => c.path.includes("/translations"))).toHaveLength(0);
  });
});
