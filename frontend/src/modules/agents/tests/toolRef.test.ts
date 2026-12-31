// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { refOf, sameRef } from "../agentsApi";

describe("odwołanie do narzędzia ze środowiskiem", () => {
  it("domyślne i wskazane środowisko to osobne narzędzia, a domyślne zapisuje się bez pola", () => {
    const base = { service_id: "s", operation: "op" };
    expect(refOf({ ...base, environment: "" })).toEqual(base);
    expect(refOf({ ...base, environment: "production" })).toEqual({ ...base, environment: "production" });
    expect(sameRef(base, { ...base, environment: "" })).toBe(true);
    expect(sameRef(base, { ...base, environment: "production" })).toBe(false);
  });
});
