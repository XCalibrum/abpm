// SPDX-License-Identifier: LicenseRef-ABPM
import { KeyRound, LogOut, Settings } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Link } from "react-router-dom";
import { useCurrentUser } from "./CurrentUser";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return (parts.length > 1 ? `${parts[0]?.[0] ?? ""}${parts[1]?.[0] ?? ""}` : name.slice(0, 2)).toUpperCase();
}

/** Mały znaczek użytkownika na dole menu; szczegóły i wylogowanie dopiero po kliknięciu. */
export function UserMenu({ compact }: { compact: boolean }) {
  const t = useT();
  const { user, logout } = useCurrentUser();
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!user) return null;
  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        aria-label={t("shell.account", { name: user.display_name })}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((o) => !o)}
        className={cn("flex items-center gap-2 rounded-md p-1 text-muted hover:bg-raised hover:text-text", !compact && "pr-2")}
      >
        <span aria-hidden className="grid h-6 w-6 place-items-center rounded-full bg-accent/15 text-[10px] font-semibold text-accent">
          {initials(user.display_name)}
        </span>
      </button>
      {open && (
        <div id={panelId} className="absolute bottom-full left-0 z-50 mb-1 w-56 rounded-lg border border-border bg-surface p-2 text-sm shadow-xl">
          <p className="truncate px-2 font-medium" data-testid="current-user">
            {user.display_name}
          </p>
          <p className="truncate px-2 text-xs text-muted">{user.username}</p>
          <Link to="/account/settings" onClick={() => setOpen(false)} className="mt-2 flex w-full items-center gap-2 rounded px-2 py-1.5 text-muted hover:bg-raised hover:text-text">
            <Settings size={14} aria-hidden />
            {t("user.my_settings")}
          </Link>
          {user.auth_enabled && (
            <>
              {user.source !== "domain" && (
                <Link to="/account/password" onClick={() => setOpen(false)} className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-muted hover:bg-raised hover:text-text">
                  <KeyRound size={14} aria-hidden />
                  {t("user.change_password")}
                </Link>
              )}
              <button type="button" onClick={() => void logout()} className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-muted hover:bg-raised hover:text-text">
                <LogOut size={14} aria-hidden />
                {t("shell.logout")}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
