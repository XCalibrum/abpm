// SPDX-License-Identifier: LicenseRef-ABPM
/** Sesja gościa strony publicznej: nagłówek do wszystkich jej żądań, ekran z kodem i wylogowanie. */
import { useEffect, useState } from "react";
import { Button } from "@/modules/design_system";
import { forgetGuest, guestHeaders, guestSession } from "@/modules/shell/GuestGate";
import { api, scopeRequests } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** `prefix`: publiczne API strony, `key`: klucz sesji w tej karcie. Zwraca licznik do ponownego wczytania widoku.
 *  Wywołaj przed efektem, który pobiera stronę. */
export function useGuestSession(prefix: string, key: string) {
  const [version, setVersion] = useState(0);
  useEffect(
    () =>
      scopeRequests(prefix, {
        headers: () => guestHeaders(key),
        onExpired: () => {
          // bez sesji nie ma czego zapominać, a ponowne wczytanie kręciłoby się w kółko
          if (!guestSession(key)) return;
          forgetGuest(key);
          setVersion((v) => v + 1);
        },
      }),
    [prefix, key],
  );
  return { version, reload: () => setVersion((v) => v + 1) };
}

export function GuestBar({ prefix, sessionKey, guest, onLogout }: { prefix: string; sessionKey: string; guest: { email: string; name: string }; onLogout: () => void }) {
  const t = useT();
  const logout = async () => {
    await api(`${prefix}/guest/logout`, { method: "POST" }).catch(() => undefined);
    forgetGuest(sessionKey);
    onLogout();
  };
  return (
    <div className="flex flex-wrap items-center justify-end gap-2 px-4 text-sm text-muted">
      <span className="min-w-0 truncate">{guest.name || guest.email}</span>
      <Button variant="ghost" onClick={() => void logout()}>
        {t("pubform.guest.logout")}
      </Button>
    </div>
  );
}
