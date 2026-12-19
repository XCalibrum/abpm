// SPDX-License-Identifier: LicenseRef-ABPM
/** Nazwa aplikacji zewnętrznej w języku interfejsu (serwer podaje nazwę po polsku), nieznany klient: nazwa z serwera. */
export function appName(t: (key: string) => string, clientId: string, fallback: string): string {
  const key = `ext.app.${clientId}`;
  const name = t(key);
  return name && name !== key ? name : fallback;
}
