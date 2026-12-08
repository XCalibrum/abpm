// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FormFill } from "@/modules/forms";
import type { Form } from "@/modules/forms";
import { formatAmount } from "../ResultValue";

const FORM: Form = {
  read_only: true,
  sections: [
    {
      title: "Credit check",
      columns: 2,
      fields: [
        { key: "status", label: "Status oceny", type: "status", required: false, help: "", options: [{ key: "20", label: "Zaakceptowane", tone: "success" }, { key: "90", label: "Odrzucone", tone: "danger" }] },
        { key: "limit", label: "Limit", type: "amount", unit: "PLN", required: false, help: "", options: [] },
        { key: "naglowek", label: "Nagłówek", type: "data", required: false, help: "", options: [] },
        { key: "odp", label: "Odpowiedź", type: "json", required: false, help: "", options: [] },
      ],
    },
  ],
};

describe("Pola wyniku", () => {
  it("status pokazuje etykietę zamiast kodu, a nieznana wartość zostaje jak jest", () => {
    const { rerender } = render(<FormFill form={FORM} values={{ status: "20" }} onChange={() => {}} label="Wynik" readOnly />);
    expect(screen.getByText("Zaakceptowane")).toBeInTheDocument();
    rerender(<FormFill form={FORM} values={{ status: "77" }} onChange={() => {}} label="Wynik" readOnly />);
    expect(screen.getByText("77")).toBeInTheDocument();
  });

  it("kwota z walutą, dane jako pary bez pustych wartości i zwinięty JSON", () => {
    render(<FormFill form={FORM} values={{ limit: 100000, naglowek: { nazwa: "Przykładowa Firma", Pusty: " " }, odp: { state: "SUCCESS" } }} onChange={() => {}} label="Wynik" readOnly />);
    expect(screen.getByText(/100\s?000 PLN/)).toBeInTheDocument();
    expect(screen.getByText("nazwa")).toBeInTheDocument();
    expect(screen.getByText("Przykładowa Firma")).toBeInTheDocument();
    expect(screen.queryByText("Pusty")).not.toBeInTheDocument();
    expect(screen.getByText("Pokaż JSON").closest("details")).not.toHaveAttribute("open");
  });

  it("brak danych to kreska, nigdy zero", () => {
    render(<FormFill form={FORM} values={{}} onChange={() => {}} label="Wynik" readOnly />);
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(4);
    expect(formatAmount(12.5, "EUR")).toMatch(/12,50 EUR/);
  });
});
