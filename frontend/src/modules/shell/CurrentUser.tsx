// SPDX-License-Identifier: LicenseRef-ABPM
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { setListUser } from "@/modules/design_system/listState";
import { api, UNAUTHORIZED_EVENT } from "@/shared/api";

/** Bieżący użytkownik z `GET /api/me` (przy wyłączonym logowaniu stub „admin”, ADR-001 D9). */
export interface Me {
  id: string;
  username: string;
  display_name: string;
  is_technical: boolean;
  permissions: string[];
  roles?: string[];
  auth_enabled: boolean;
  /** `domain` = hasło sprawdza dostawca tożsamości, nie XBPM */
  source?: "local" | "domain";
  /** hasło nadał administrator: zanim cokolwiek zrobisz, ustaw własne */
  must_change_password?: boolean;
}

interface CurrentUserValue {
  user: Me | null;
  can: (permission: string) => boolean;
  login: (username: string, password: string, domain?: boolean) => Promise<void>;
  logout: () => Promise<void>;
  /** ponowne pobranie `/me` (np. po wymuszonej zmianie hasła) */
  refresh: () => Promise<void>;
  /** sesja wygasła w trakcie pracy (pokazuje komunikat nad formularzem logowania) */
  expired: boolean;
  /** trzeba pokazać logowanie (brak sesji / 401) — odróżnia stan od „ciążącego" pierwszego `/me` */
  needsLogin: boolean;
}

const Ctx = createContext<CurrentUserValue>({ user: null, can: () => false, login: async () => undefined, logout: async () => undefined, refresh: async () => undefined, expired: false, needsLogin: true });

export function CurrentUserProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null);
  const [needsLogin, setNeedsLogin] = useState(false);
  const [expired, setExpired] = useState(false);
  // 401 u kogoś, kto jeszcze się nie zalogował, to zwykłe wejście na stronę, a nie wygasła sesja
  const signedIn = useRef(false);
  signedIn.current ||= user !== null;

  // Przejściowy błąd (restart węzła API, 502 z proxy, brak sieci) nie może zostawić aplikacji bez użytkownika:
  // ponawiamy `/me` z rosnącą przerwą (do 10 s), aż serwer odpowie użytkownikiem albo 401.
  useEffect(() => {
    const ctrl = new AbortController();
    let timer: number | undefined;
    const load = (attempt: number) => {
      api<Me>("/me", { signal: ctrl.signal }).then(
        (me) => {
          setListUser(me.id);
          setUser(me);
          setNeedsLogin(false);
        },
        (e: unknown) => {
          if (ctrl.signal.aborted) return;
          if ((e as { status?: number }).status === 401) {
            setNeedsLogin(true);
            return;
          }
          timer = window.setTimeout(() => load(attempt + 1), Math.min(10_000, 500 * 2 ** attempt));
        },
      );
    };
    load(0);
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    const onUnauthorized = () => {
      setUser(null);
      setExpired(signedIn.current);
      setNeedsLogin(true);
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  useEffect(() => setListUser(user?.id), [user?.id]);

  const login = useCallback(async (username: string, password: string, domain = false) => {
    const me = await api<Me>("/auth/login", { method: "POST", body: { username, password, ...(domain ? { domain: true } : {}) } });
    setListUser(me.id);
    setUser(me);
    setExpired(false);
    setNeedsLogin(false);
  }, []);

  const logout = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    signedIn.current = false;
    setUser(null);
    setExpired(false);
    setNeedsLogin(true);
  }, []);

  const refresh = useCallback(async () => setUser(await api<Me>("/me")), []);

  // zmiana (`x.manage`) obejmuje podgląd (`x.view`), tak samo jak na serwerze
  const can = (permission: string) =>
    !!user &&
    (user.permissions.includes("*") ||
      user.permissions.includes(permission) ||
      (permission.endsWith(".view") && user.permissions.includes(`${permission.slice(0, -5)}.manage`)));
  // Provider tylko dostarcza dane sesji (`user`, `login`, `logout`, `can`, `expired`, `needsLogin`).
  // Decyzja, co renderować (logowanie / ładowanie / aplikacja), należy do `AuthGate` (ADR-001 D9) —
  // dzięki temu `renderApp` w testach komponentowych (bez `<App/>`) renderuje synchronicznie, nie czekając na `/me`.
  return <Ctx.Provider value={{ user, can, login, logout, refresh, expired, needsLogin }}>{children}</Ctx.Provider>;
}

export function useCurrentUser(): CurrentUserValue {
  return useContext(Ctx);
}
