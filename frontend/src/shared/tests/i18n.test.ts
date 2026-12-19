// SPDX-License-Identifier: LicenseRef-ABPM
import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { applyTranslations, DICTIONARIES, getLocale, hasKey, resolveLocale, setLocale, t, useLocale, useT } from "../i18n";

describe("i18n: locale", () => {
  afterEach(() => setLocale("pl"));

  it("w testach domyślnie PL (setup wymusza, mimo navigator.language = en-US w jsdom)", () => {
    expect(getLocale()).toBe("pl");
    expect(t("common.save")).toBe("Zapisz");
  });

  it("setLocale przełącza słownik i zapisuje wybór w localStorage", () => {
    setLocale("en");
    expect(getLocale()).toBe("en");
    expect(t("common.save")).toBe("Save");
    expect(localStorage.getItem("abpm.locale")).toBe("en");
    setLocale("pl");
    expect(t("common.save")).toBe("Zapisz");
    expect(localStorage.getItem("abpm.locale")).toBe("pl");
  });

  it("PL i EN mają identyczne zestawy kluczy", () => {
    const plKeys = Object.keys(DICTIONARIES.pl).sort();
    const enKeys = Object.keys(DICTIONARIES.en).sort();
    expect(enKeys).toEqual(plKeys);
  });

  it("interpolacja {nazwa} działa w obu językach", () => {
    setLocale("en");
    expect(t("chat.meta.turns", { n: 3 })).toBe("3 turns");
    setLocale("pl");
    expect(t("chat.meta.turns", { n: 3 })).toBe("3 tur");
  });

  it("hasKey rozpoznaje klucze w obu językach", () => {
    expect(hasKey("common.save")).toBe(true);
    setLocale("en");
    expect(hasKey("common.save")).toBe(true);
    expect(hasKey("no.such.key")).toBe(false);
  });

  it("useT ponownie renderuje komponenty po zmianie języka", () => {
    const { result, rerender } = renderHook(() => useT());
    expect(result.current("common.save")).toBe("Zapisz");
    setLocale("en");
    rerender();
    expect(result.current("common.save")).toBe("Save");
  });
});

describe("i18n: useLocale", () => {
  afterEach(() => setLocale("pl"));

  it("zwraca bieżący język i reakuje na setLocale", () => {
    const { result, rerender } = renderHook(() => useLocale());
    expect(result.current).toBe("pl");
    setLocale("en");
    rerender();
    expect(result.current).toBe("en");
    setLocale("pl");
    rerender();
    expect(result.current).toBe("pl");
  });
});

describe("i18n: resolveLocale (negocjacja z przeglądarki)", () => {
  it("dopasowuje pełny tag i sam język", () => {
    expect(resolveLocale(["pl-PL", "pl"])).toBe("pl");
    expect(resolveLocale(["pl"])).toBe("pl");
    expect(resolveLocale(["en-US"])).toBe("en");
    expect(resolveLocale("pl-PL")).toBe("pl");
  });

  it("nieznany język → fallback (EN)", () => {
    expect(resolveLocale(["de-DE", "uk-UA"])).toBe("en");
    expect(resolveLocale([])).toBe("en");
    expect(resolveLocale(null)).toBe("en");
    expect(resolveLocale(undefined)).toBe("en");
    expect(resolveLocale("")).toBe("en");
  });

  it("respektuje priorytet przeglądarki — pierwszy obsługiwany wygrywa", () => {
    expect(resolveLocale(["uk-UA", "pl-PL", "en-US"])).toBe("pl");
    expect(resolveLocale(["de-DE", "en-GB", "pl"])).toBe("en");
  });
});
describe("i18n: języki i nadpisania z aplikacji", () => {
  afterEach(() => {
    applyTranslations({ languages: [{ code: "pl", name: "Polski", builtin: true, slot: 1 }, { code: "en", name: "English", builtin: true, slot: 2 }], overrides: {} });
    setLocale("pl");
  });

  it("nadpisanie ma pierwszeństwo, a własny język bierze braki z polskiego", () => {
    applyTranslations({
      languages: [
        { code: "pl", name: "Polski", builtin: true, slot: 1 },
        { code: "en", name: "English", builtin: true, slot: 2 },
        { code: "de", name: "Deutsch", builtin: false, slot: null },
      ],
      overrides: { pl: { "common.save": "Zachowaj" }, de: { "common.cancel": "Abbrechen" } },
    });
    expect(t("common.save")).toBe("Zachowaj");
    setLocale("de");
    expect(t("common.cancel")).toBe("Abbrechen");
    expect(t("common.close")).toBe("Zamknij");
    setLocale("en");
    expect(t("common.save")).toBe("Save");
  });

  it("nieznany język nie jest przyjmowany", () => {
    setLocale("xx");
    expect(getLocale()).toBe("pl");
  });
});
