// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { FormBuilder } from "../FormBuilder";
import { FormFill } from "../FormFill";
import { emptyForm, type Form, type Values } from "../formModel";

const FORM: Form = { sections: [{ title: "", fields: [{ key: "odbiorcy", label: "Odbiorcy", type: "group", required: true, help: "", options: [] }] }] };

function Fill() {
  const [values, setValues] = useState<Values>({});
  return (
    <>
      <FormFill form={FORM} values={values} onChange={setValues} label="Start" />
      <output data-testid="values">{JSON.stringify(values)}</output>
    </>
  );
}

describe("Parametry Użytkownik i Grupa", () => {
  it("paleta parametrów procesu ma oba typy, zwykły formularz nie", () => {
    const { unmount } = renderApp(<FormBuilder form={emptyForm()} onChange={() => undefined} mode="params" />);
    const palette = screen.getByRole("navigation", { name: "Pola" });
    expect(within(palette).getByRole("button", { name: "Dodaj pole: Użytkownik" })).toBeInTheDocument();
    expect(within(palette).getByRole("button", { name: "Dodaj pole: Grupa użytkowników" })).toBeInTheDocument();
    unmount();
    renderApp(<FormBuilder form={emptyForm()} onChange={() => undefined} />);
    expect(screen.queryByRole("button", { name: "Dodaj pole: Użytkownik" })).toBeNull();
  });

  it("grupa wybierana w oknie z szukaniem, wartość to identyfikator", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /sharing/groups": () => ({ json: { items: [{ id: "g1", name: "Serwis", description: "" }], total: 1 } }),
    });
    const user = userEvent.setup();
    renderApp(<Fill />);
    await user.click(await screen.findByRole("button", { name: "Wybierz: Odbiorcy *" }));
    await user.click(await screen.findByRole("radio", { name: /Serwis/ }));
    expect(screen.getByTestId("values").textContent).toBe(JSON.stringify({ odbiorcy: "g1" }));
    expect(screen.getByRole("button", { name: "Wybierz: Odbiorcy *" })).toHaveTextContent("Serwis");
  });
});
