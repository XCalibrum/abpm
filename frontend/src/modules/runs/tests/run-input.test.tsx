// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RunInput, splitInput } from "../RunInput";

const INPUT =
  "Parametry procesu:\n- OrderId: 1\n- Products: \n  1. IBAN: 123; Nazwa: Suszarka\n" +
  '```abpm-table\n[{"IBAN":"123","Nazwa":"Suszarka"}]\n```\n\nZdarzenie „NewOrder”:\n\n{"Id":"1"}';

describe("RunInput", () => {
  it("rozbija tekst na część opisową, tabelę i JSON zdarzenia", () => {
    expect(splitInput(INPUT).map((p) => p.kind)).toEqual(["text", "table", "text", "json"]);
  });

  it("pokazuje tabelę i sformatowany JSON zamiast surowego bloku", () => {
    render(<RunInput text={INPUT} />);
    expect(screen.getByRole("columnheader", { name: "IBAN" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "Suszarka" })).toBeTruthy();
    expect(screen.queryByText(/abpm-table/)).toBeNull();
    expect(screen.getByText(/"Id": "1"/)).toBeTruthy();
  });
});
