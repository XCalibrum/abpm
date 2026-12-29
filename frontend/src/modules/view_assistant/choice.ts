// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Wybrany agent dla rodzaju ekranu (nie dla każdego rekordu) w ciasteczku: 50 ostatnich wyborów w zwartym zapisie
 * `rodzaj:id|rodzaj:id`. To tylko podpowiedź, serwer sprawdza agenta przy otwarciu i przy każdej wiadomości.
 */
import type { ScreenSnapshot } from "./screen";

const COOKIE = "abpm_view_agents";
const MAX = 50;

/** Rodzaj ekranu: lista albo formularz rekordów, a poza nimi początek adresu bez identyfikatorów. */
export function screenKey(screen: ScreenSnapshot): string {
  // listy rozróżnia adres, a rekordy (lista i formularz) rodzaj: inaczej każdy obiekt miałby osobny wybór
  if (screen.kind === "object_data" || screen.kind === "record") return screen.kind;
  const parts = screen.path.split(/[?#]/)[0]!.split("/").filter(Boolean);
  return (parts.slice(0, parts[0] === "config" ? 2 : 1).join("/") || "home").slice(0, 30);
}

function read(): [string, string][] {
  const hit = document.cookie.split("; ").find((c) => c.startsWith(`${COOKIE}=`));
  if (!hit) return [];
  try {
    return decodeURIComponent(hit.slice(COOKIE.length + 1))
      .split("|")
      .map((x) => x.split(":") as [string, string])
      .filter((x) => x.length === 2);
  } catch {
    return [];
  }
}

export const chosenAgent = (key: string): string | null => read().find(([k]) => k === key)?.[1] ?? null;

export function rememberAgent(key: string, agentId: string): void {
  const next = [...read().filter(([k]) => k !== key), [key, agentId] as [string, string]].slice(-MAX);
  document.cookie = `${COOKIE}=${encodeURIComponent(next.map((x) => x.join(":")).join("|"))}; path=/; max-age=31536000; SameSite=Lax`;
}
