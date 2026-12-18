// SPDX-License-Identifier: LicenseRef-ABPM
import { savedLocally } from "@/shared/saveStatus";
/** Preferencje Zatoki i sceny w czacie (tylko ta przeglądarka, `localStorage` w `try/catch`). */

const EFFECTS_KEY = "abpm.live.effects";
const CHAT_SEA_KEY = "abpm.chat.sea";

function read(key: string, fallback: boolean): boolean {
  try {
    const v = localStorage.getItem(key);
    return v === null ? fallback : v === "1";
  } catch {
    return fallback;
  }
}

function save(key: string, on: boolean): void {
  try {
    localStorage.setItem(key, on ? "1" : "0");
    savedLocally();
  } catch {
    /* preferencja tylko na tę sesję */
  }
}

/** Pociski i dym w Zatoce (domyślnie włączone). */
export const readEffects = () => read(EFFECTS_KEY, true);
export const saveEffects = (on: boolean) => save(EFFECTS_KEY, on);
/** Scena w czacie (domyślnie włączona), osobno dla każdego konta. Bez własnego wyboru: dawny wspólny. */
const chatSeaKey = (userId?: string) => (userId ? `${CHAT_SEA_KEY}.${userId}` : CHAT_SEA_KEY);
export const readChatSea = (userId?: string) => read(chatSeaKey(userId), read(CHAT_SEA_KEY, true));
export const saveChatSea = (on: boolean, userId?: string) => save(chatSeaKey(userId), on);
