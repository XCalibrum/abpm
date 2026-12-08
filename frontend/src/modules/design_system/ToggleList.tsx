// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Switch } from "./Switch";

export interface ToggleItem {
  key: string;
  label: string;
  /** druga linia (opis, rodzaj) */
  detail?: string;
  checked: boolean;
  disabled?: boolean;
  /** znaczniki po prawej (np. „tylko odczyt”) */
  badge?: ReactNode;
  /** gdy podane, nazwa jest odnośnikiem do szczegółu obiektu (np. `/config/skills/{id}`) */
  to?: string;
}

/** Wybór wielu elementów: wiersz = przełącznik + nazwa + opis; ten sam wygląd w każdej karcie. */
export function ToggleList({ label, items, onToggle }: { label: string; items: ToggleItem[]; onToggle: (key: string, on: boolean) => void }) {
  return (
    <ul aria-label={label} className="divide-y divide-border">
      {items.map((it) => (
        <li key={it.key} className="flex items-center gap-2 py-1.5">
          <span className="min-w-0 flex-1">
            {it.to ? (
              <span className="flex items-center gap-2">
                <Switch checked={it.checked} disabled={it.disabled} onChange={(on) => onToggle(it.key, on)} ariaLabel={it.label} />
                <Link to={it.to} className="min-w-0 truncate link">
                  {it.label}
                </Link>
              </span>
            ) : (
              <Switch className="flex w-full min-w-0 [&>label]:min-w-0 [&>label]:break-words" checked={it.checked} disabled={it.disabled} onChange={(on) => onToggle(it.key, on)} label={it.label} />
            )}
            {it.detail && <span className="block break-words pl-11 text-xs text-muted">{it.detail}</span>}
          </span>
          {it.badge}
        </li>
      ))}
    </ul>
  );
}
