// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { t } from "@/shared/i18n";
import { predecessors } from "../muting";
import type { ProcessSpec, Step } from "../processApi";
import { describeSource, parseExpr, toExpr } from "../sourceExpr";

const step = (id: string, kind: Step["kind"] = "task", title = id.toUpperCase()): Step => ({ id, pool: "p1", kind, title, instructions: "", max_rounds: 3 });
const edge = (id: string, source: string, target: string, kind: "next" | "rework" | "error" = "next") => ({ id, source, target, kind, condition: "" });

// a → g (bramka) → b | c → d → e, d ↺ b (poprawka), x poza ścieżką d
const SPEC: ProcessSpec = {
  name: "P",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [step("a", "task", "Weryfikacja klienta"), step("g", "gate"), step("b"), step("c"), step("d"), step("e"), step("x")],
  edges: [edge("1", "a", "g"), edge("2", "g", "b"), edge("3", "g", "c"), edge("4", "b", "d"), edge("5", "c", "d"), edge("6", "d", "e"), edge("7", "d", "b", "rework"), edge("8", "e", "x")],
  start: "a",
  inputs: { sections: [{ title: "", fields: [{ key: "nr", label: "Numer zamówienia", type: "text", required: false, help: "", options: [] }] }] },
};

describe("kroki poprzedzające", () => {
  it("rozgałęzienie i pętla: wszystkie kroki przed d, bez kroków po nim", () => {
    expect([...predecessors(SPEC, "d")].sort()).toEqual(["a", "b", "c", "g"]);
    // pętla poprawki: d poprzedza b, ale b nie jest swoim poprzednikiem
    expect([...predecessors(SPEC, "b")].sort()).toEqual(["a", "b", "c", "d", "g"].filter((x) => x !== "b"));
    expect(predecessors(SPEC, "a").size).toBe(0);
    expect(predecessors(SPEC, "x").has("e")).toBe(true);
  });
});

describe("wyrażenia źródeł", () => {
  it("wybór zapisuje wyrażenie i odczytuje je z powrotem", () => {
    for (const expr of ["input:nr", "input:customer.company.name", "step:a", "field:a.nip", "data:a.klient.nip", "tool:a.getCustomer.adres.miasto", "row:nip", "const:PL", "system:run_link"]) {
      expect(toExpr(parseExpr(expr)!)).toBe(expr);
    }
    expect(parseExpr("Zaakceptowane")).toEqual({ kind: "const", text: "Zaakceptowane" });
    expect(parseExpr("tpl:{input:a}-{row:#}")).toBeNull();
  });

  it("opis po ludzku, bez prefiksów i kropek", () => {
    expect(describeSource("tool:a.getCustomer.adres.miasto", SPEC, t)).toBe("Weryfikacja klienta > getCustomer > adres > miasto");
    expect(describeSource("input:nr", SPEC, t)).toBe("Start > Numer zamówienia");
    expect(describeSource("data:a.pozycje.0.cena", SPEC, t)).toBe("Weryfikacja klienta > Dane agenta > pozycje > #1 > cena");
    expect(describeSource("const:PL", SPEC, t)).toBe("Stała: PL");
    expect(describeSource("step:a", SPEC, t)).toBe("Weryfikacja klienta > Cały wynik");
    expect(describeSource("", SPEC, t)).toBe("Nie wybrano");
  });

  it("stare ręczne wyrażenie: najlepszy opis albo „Wartość z kroku X (ścieżka niestandardowa)”", () => {
    expect(describeSource("tpl:{data:a.nip}-{row:#}", SPEC, t)).toBe("Wartość z kroku Weryfikacja klienta (ścieżka niestandardowa)");
    expect(describeSource("tpl:{row:#}", SPEC, t)).toBe("Ścieżka niestandardowa");
    expect(describeSource("data:zniknal.nip", SPEC, t)).toBe("Ścieżka niestandardowa");
  });
});
