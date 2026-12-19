// SPDX-License-Identifier: LicenseRef-ABPM
import { afterEach, describe, expect, it } from "vitest";
import { setLocale, t } from "@/shared/i18n";
import { appName } from "../appName";

describe("nazwa aplikacji zewnętrznej", () => {
  afterEach(() => setLocale("pl"));
  it("tłumaczy znane aplikacje, a nieznanej zostawia nazwę z serwera", () => {
    setLocale("en");
    expect(appName(t, "xbpm-desktop", "XBPM na pulpicie")).toBe("XBPM Desktop");
    expect(appName(t, "inna-aplikacja", "Inna aplikacja")).toBe("Inna aplikacja");
    setLocale("pl");
    expect(appName(t, "xbpm-desktop", "x")).toBe("XBPM na pulpicie");
  });
});
