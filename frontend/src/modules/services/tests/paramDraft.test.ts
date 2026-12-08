// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { emptyParam, paramBody, paramDraft } from "../paramDraft";

describe("parametr operacji w formularzu", () => {
  it("lista z dozwolonymi wartościami i stylem csv wraca do tego samego schematu", () => {
    const param = { name: "hourly", location: "query" as const, required: false, description: "d", style: "csv" as const, schema: { type: "array", items: { type: "string", enum: ["a", "b"] }, description: "x" } };
    const draft = paramDraft(param);
    expect(draft).toMatchObject({ type: "array", options: "a, b", style: "csv" });
    const body = paramBody(draft);
    expect(body.schema).toEqual(param.schema);
    expect(body.style).toBe("csv");
  });

  it("liczba z zakresem, domyślną i wartością stałą", () => {
    const draft = { ...emptyParam(), name: "forecast_days", type: "integer" as const, min: "0", max: "16", def: "7" };
    expect(paramBody(draft).schema).toEqual({ type: "integer", minimum: 0, maximum: 16, default: 7 });
    const fixed = paramBody({ ...emptyParam(), name: "models", fixed: "dwd_icon_seamless", required: true });
    expect(fixed).toMatchObject({ fixed: "dwd_icon_seamless", required: false });
  });

  it("nieznane klucze schematu zostają nietknięte, a ręczny JSON ma pierwszeństwo", () => {
    const draft = paramDraft({ name: "d", location: "query", required: false, description: "", schema: { type: "string", format: "date" } });
    expect(paramBody(draft).schema).toEqual({ type: "string", format: "date" });
    expect(paramBody({ ...draft, raw: '{"type":"integer"}' }).schema).toEqual({ type: "integer" });
  });
});

describe("etykieta parametru", () => {
  it("etykieta przechodzi przez szkic, nazwa API zostaje bez zmian", () => {
    const draft = paramDraft({ name: "custNo", label: "Numer klienta", location: "query", required: false, description: "", schema: { type: "string" } });
    expect(draft.label).toBe("Numer klienta");
    expect(paramBody({ ...draft, label: " Nr klienta " })).toMatchObject({ name: "custNo", label: "Nr klienta" });
    expect(paramDraft({ name: "x", location: "query", required: false, description: "", schema: {} }).label).toBe("");
  });
});
