// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useState } from "react";

const COOKIE = "abpm_cards";
const MAX_AGE = 60 * 60 * 24 * 365;

function read(): Record<string, boolean> {
  try {
    const raw = document.cookie.split("; ").find((c) => c.startsWith(`${COOKIE}=`));
    return raw ? (JSON.parse(decodeURIComponent(raw.slice(COOKIE.length + 1))) as Record<string, boolean>) : {};
  } catch {
    return {};
  }
}

function write(state: Record<string, boolean>): void {
  try {
    document.cookie = `${COOKIE}=${encodeURIComponent(JSON.stringify(state))}; path=/; max-age=${MAX_AGE}; SameSite=Lax`;
  } catch {
    /* ciasteczka zablokowane — stan tylko na tę wizytę */
  }
}

/** Zwinięcie karty zapamiętane w ciasteczku (po kluczu karty, np. `agent.rules`); domyślnie rozwinięta. */
export function useCardCollapsed(key: string | undefined): [boolean, () => void] {
  const [collapsed, setCollapsed] = useState(() => (key ? read()[key] === true : false));
  const toggle = useCallback(() => {
    if (!key) return;
    setCollapsed((cur) => {
      const next = !cur;
      const all = read();
      if (next) all[key] = true;
      else delete all[key];
      write(all);
      return next;
    });
  }, [key]);
  return [collapsed, toggle];
}
