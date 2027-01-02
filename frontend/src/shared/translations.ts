// SPDX-License-Identifier: LicenseRef-ABPM
import { api } from "./api";
import { applyTranslations, type Language } from "./i18n";

export type TranslationsData = { languages: Language[]; overrides: Record<string, Record<string, string>> };

/** Pobiera języki i nadpisane teksty (bez logowania, błąd zostawia ostatnie znane). */
export function syncTranslations(): Promise<void> {
  return api<TranslationsData>("/translations").then(applyTranslations).catch(() => undefined);
}

export const addLanguage = (code: string, name: string) =>
  api("/translations/languages", { method: "POST", body: { code, name } }).then(syncTranslations);

export const removeLanguage = (code: string) => api(`/translations/languages/${encodeURIComponent(code)}`, { method: "DELETE" }).then(syncTranslations);

export const setMainLanguages = (first: string, second: string) =>
  api("/translations/main", { method: "PUT", body: { first, second } }).then(syncTranslations);

export const saveText = (locale: string, key: string, value: string) =>
  api(`/translations/${encodeURIComponent(locale)}/${encodeURIComponent(key)}`, { method: "PUT", body: { value } }).then(syncTranslations);

export const resetText = (locale: string, key: string) =>
  api(`/translations/${encodeURIComponent(locale)}/${encodeURIComponent(key)}`, { method: "DELETE" }).then(syncTranslations);
