// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AiFieldAssistant, patchFromProposal } from "../AiFieldAssistant";
import type { FormField } from "../formModel";
import { mockApi } from "@/test/utils";

const FIELD = { key: "kursy", label: "Kursy", type: "table", required: true, help: "", options: [], source: "manual", step: "", part: "summary" } as FormField;
const PROPOSAL = { ...FIELD, key: "", label: "Kursy walut", source: "const", select: "none", columns: [{ key: "waluta", label: "Waluta", format: "text", align: "left", width: "narrow" }, { key: "kurs", label: "Kurs", format: "number", align: "right", width: "auto" }], rows: [{ waluta: "EUR", kurs: "4.30" }] } as unknown as FormField;

describe("Asystent AI pola formularza", () => {
  it("opis wysyła rodzaj pola, propozycja jest tylko podglądem, a zmiany wchodzą dopiero po „Zastosuj”", async () => {
    const user = userEvent.setup();
    const applied: Partial<FormField>[] = [];
    const calls = mockApi({ "POST /forms/suggest-field": () => ({ json: { field: PROPOSAL } }) });
    render(<AiFieldAssistant field={FIELD} onApply={(p) => applied.push(p)} />);
    const suggest = screen.getByRole("button", { name: /Zaproponuj z AI/ });
    expect(suggest).toBeDisabled();
    await user.click(screen.getByLabelText("Opisz, jak ma wyglądać ten element"));
    await user.paste("tabela z kursami walut");
    await user.click(suggest);
    const box = await screen.findByRole("group", { name: "Propozycja AI" });
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ type: "table", description: "tabela z kursami walut", label: "Kursy" });
    expect(box).toHaveTextContent("Waluta (text, left), Kurs (number, right)");
    expect(box).toHaveTextContent("Wiersze: 1");
    expect(applied).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Zastosuj" }));
    expect(applied).toHaveLength(1);
    expect(applied[0]).toMatchObject({ label: "Kursy walut", type: "table", source: "const" });
    expect(applied[0]).not.toHaveProperty("key");
    expect(screen.queryByRole("group", { name: "Propozycja AI" })).not.toBeInTheDocument();
  });

  it("błąd walidacji AI wraca jako czytelny komunikat, bez cichego odrzucenia", async () => {
    const user = userEvent.setup();
    const applied: Partial<FormField>[] = [];
    mockApi({ "POST /forms/suggest-field": () => ({ status: 422, json: { error: { code: "engine.suggest_invalid", message: "AI zaproponowała pole, którego nie da się użyć. Zmień opis i spróbuj ponownie.", issues: [] } } }) });
    render(<AiFieldAssistant field={FIELD} onApply={(p) => applied.push(p)} />);
    await user.click(screen.getByLabelText("Opisz, jak ma wyglądać ten element"));
    await user.paste("tabela");
    await user.click(screen.getByRole("button", { name: /Zaproponuj z AI/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("AI zaproponowała pole, którego nie da się użyć");
    expect(applied).toHaveLength(0);
  });

  it("odrzucenie propozycji niczego nie zmienia", async () => {
    const user = userEvent.setup();
    const applied: Partial<FormField>[] = [];
    mockApi({ "POST /forms/suggest-field": () => ({ json: { field: PROPOSAL } }) });
    render(<AiFieldAssistant field={FIELD} onApply={(p) => applied.push(p)} />);
    await user.click(screen.getByLabelText("Opisz, jak ma wyglądać ten element"));
    await user.paste("tabela");
    await user.click(screen.getByRole("button", { name: /Zaproponuj z AI/ }));
    await user.click(await screen.findByRole("button", { name: "Odrzuć" }));
    expect(applied).toHaveLength(0);
  });

  it("patchFromProposal zachowuje rodzaj i ustawienia AI pola, bez klucza", () => {
    const patch = patchFromProposal({ ...PROPOSAL, type: "text" } as FormField, { ...FIELD, ai: true, prompt: "x" } as FormField);
    expect(patch.type).toBe("table");
    expect(patch.ai).toBe(true);
    expect(patch).not.toHaveProperty("key");
  });
});
