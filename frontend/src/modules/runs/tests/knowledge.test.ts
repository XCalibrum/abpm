// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { knowledge } from "../RunStartPage";
import type { RunDetail } from "../runsApi";

describe("knowledge", () => {
  it("składa wejście, wyniki kroków i wynik", () => {
    const run = {
      name: "Wytwarzanie",
      input: "zlecenie",
      result: "gotowe",
      error: null,
      steps: [{ title: "Analiza", output: "wnioski" }, { title: "Pusty", output: "" }],
    } as unknown as RunDetail;
    const text = knowledge(run, (k) => k);
    expect(text).toContain("# Wytwarzanie");
    expect(text).toContain("### Analiza\n\nwnioski");
    expect(text).not.toContain("Pusty");
    expect(text).toContain("## result\n\ngotowe");
  });
});
