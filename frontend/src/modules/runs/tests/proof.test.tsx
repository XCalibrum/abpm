// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PROOF_EN, PROOF_PL } from "@/shared/i18n.proof";
import type { RunStep, StepProofResult } from "../runsApi";
import { StepProof, resultProof } from "../StepProof";

const show = (proof: StepProofResult | null) => render(<StepProof proof={proof} />);

describe("Wyrok kroku „Wynik z dowodem”", () => {
  it("wymienia niepotwierdzone wartości z powodem i mówi o poprawce", () => {
    show({ confirmed: 4, unchecked: 1, unproven_count: 3, unproven: [{ text: "1 240,50 zł", reason: "not_in_sources" }, { text: "23%", reason: "declared" }], fix: "done" });
    const box = screen.getByRole("region", { name: "Sprawdzenie ze źródłami" });
    expect(box).toHaveTextContent("Potwierdzone w źródle: 4");
    expect(box).toHaveTextContent("Niepotwierdzone w źródle: 3");
    expect(box).toHaveTextContent("1 240,50 zł (nie ma w źródłach)");
    expect(box).toHaveTextContent("23% (własna wiedza agenta)");
    expect(box).toHaveTextContent("i jeszcze 1");
    expect(box).toHaveTextContent("Nie do sprawdzenia: 1");
    expect(box).toHaveTextContent("Agent poprawił wynik po sprawdzeniu.");
  });

  it("gdy wszystko ma pokrycie, nie straszy", () => {
    show({ confirmed: 2, unchecked: 0, unproven_count: 0, unproven: [], fix: "none" });
    expect(screen.getByRole("region")).not.toHaveTextContent("Niepotwierdzone");
  });

  it("mówi, gdy sprawdzenie zawiodło, a krok bez pola nie pokazuje nic", () => {
    show({ failed: true });
    expect(screen.getByText("Nie udało się sprawdzić tego wyniku ze źródłami.")).toBeInTheDocument();
    expect(show(null).container).toBeEmptyDOMElement();
  });

  it("wynik przebiegu bierze wyrok z kroku, z którego pochodzi", () => {
    const step = (output: string, proof: StepProofResult | null, voided = false) => ({ output, proof, voided }) as RunStep;
    const steps = [step("A", { confirmed: 1 }), step("B", { confirmed: 2 }), step("B", { confirmed: 3 }, true), step("", null)];
    expect(resultProof({ result: "B", steps })).toEqual({ confirmed: 2 });
    expect(resultProof({ result: "C", steps })).toBeUndefined();
  });

  it("teksty mają oba języki i nie obiecują prawdy", () => {
    expect(Object.keys(PROOF_EN).sort()).toEqual(Object.keys(PROOF_PL).sort());
    expect(Object.values(PROOF_PL).join(" ")).not.toMatch(/(?<!s)prawd|—|;/i);
    expect(Object.values(PROOF_EN).join(" ")).not.toMatch(/\btrue\b|truth|—|;/i);
  });
});
