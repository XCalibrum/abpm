// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Router, w którym pasek adresu i `href` są zdaniami, a aplikacja dalej widzi ścieżki kanoniczne (te z `App.tsx`).
 * Zastępuje `BrowserRouter`. Podmiana adresu (język, poznana nazwa, stary adres) idzie przez `replaceState` z tym
 * samym stanem wpisu: bez nowego wpisu w historii, bez przeładowania ekranu i bez utraty pozycji przewijania.
 */
import { startTransition, useContext, useEffect, useLayoutEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import { createPath, parsePath, Router, UNSAFE_createBrowserHistory, UNSAFE_NavigationContext, type Navigator, type To } from "react-router-dom";
import { useCurrentUser } from "@/modules/shell";
import { getLocale, useLocale } from "@/shared/i18n";
import { useSaveStatus } from "@/shared/saveStatus";
import { NameStore } from "./nameStore";
import { parseAddress, refsOf, toSentence, type Lang } from "./translate";

export const PENDING_PATH = "/__pending";
export const MISSING_PATH = "/__missing";

const lang = (locale: string): Lang => (locale === "pl" ? "pl" : "en");

/** Nowe nazwy i zmiana języka przerysowują odnośniki. `navigate` zostaje tą samą funkcją (ten sam `navigator`). */
function RefreshLinks({ stamp, children }: { stamp: string; children: ReactNode }) {
  const context = useContext(UNSAFE_NavigationContext);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `stamp` celowo tworzy nowy obiekt kontekstu
  const value = useMemo(() => ({ ...context }), [context, stamp]);
  return <UNSAFE_NavigationContext.Provider value={value}>{children}</UNSAFE_NavigationContext.Provider>;
}

export function SentenceRouter({ children }: { children: ReactNode }) {
  const { user } = useCurrentUser();
  const locale = useLocale();
  const saved = useSaveStatus();
  const [store] = useState(() => new NameStore());
  const [history] = useState(() => UNSAFE_createBrowserHistory({ v5Compat: true }));
  const [entry, setEntry] = useState(() => ({ action: history.action, location: history.location }));
  useLayoutEffect(() => history.listen((next) => startTransition(() => setEntry(next))), [history]);
  const version = useSyncExternalStore(store.subscribe, store.version);

  const navigator = useMemo<Navigator>(() => {
    const shown = (to: To) => {
      const path = typeof to === "string" ? parsePath(to) : to;
      if (path.pathname === undefined) return path;
      const { canonical } = parseAddress(path.pathname, store);
      return canonical === undefined ? path : { ...path, pathname: toSentence(canonical, lang(getLocale()), store, store.want) };
    };
    return {
      createHref: (to) => createPath(shown(to)),
      push: (to, state) => history.push(shown(to), state),
      replace: (to, state) => history.replace(shown(to), state),
      go: (delta) => history.go(delta),
    };
  }, [history, store]);

  const { pathname: address, search, hash, state, key } = entry.location;
  const parsed = useMemo(() => parseAddress(address, store), [address, store, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const missing = parsed.pending?.some((ref) => store.failed(ref)) ?? false;
  const canonical = parsed.canonical ?? (missing ? MISSING_PATH : PENDING_PATH);
  const location = useMemo(() => ({ pathname: canonical, search, hash, state, key }), [canonical, search, hash, state, key]);

  useEffect(() => store.setUser(user?.id), [store, user?.id]);
  useEffect(() => store.forgetFailures(), [store, address]);

  const pendingKey = parsed.pending?.map((p) => `${p.kind}:${p.ref}`).join(",") ?? "";
  useEffect(() => {
    if (!user?.id || !parsed.pending || missing) return;
    const stops = parsed.pending.map((ref) => store.resolve(ref));
    return () => stops.forEach((stop) => stop());
  }, [store, user?.id, pendingKey, missing]); // eslint-disable-line react-hooks/exhaustive-deps

  // nazwy widocznego ekranu odświeżamy po wejściu na niego i po zapisie (zmiana nazwy zmienia adres)
  useEffect(() => {
    if (saved.phase !== "saved" && saved.phase !== "idle") return;
    if (saved.phase === "saved") store.markStale();
    refsOf(canonical).forEach(store.want);
  }, [store, canonical, saved]);

  // pasek adresu zawsze pokazuje zdanie w bieżącym języku, także po wejściu ze starego albo obcojęzycznego adresu
  useEffect(() => {
    if (parsed.canonical === undefined) return;
    // w trakcie przechodzenia na inny ekran adres jest już nowy, a ten render jeszcze stary
    if (parseAddress(window.location.pathname, store).canonical !== parsed.canonical) return;
    const wanted = toSentence(parsed.canonical, lang(locale), store, store.want);
    if (wanted !== window.location.pathname) window.history.replaceState(window.history.state, "", `${wanted}${window.location.search}${window.location.hash}`);
  }, [store, parsed, locale, version]);

  return (
    <Router location={location} navigationType={entry.action} navigator={navigator}>
      <RefreshLinks stamp={`${locale}#${version}`}>{children}</RefreshLinks>
    </Router>
  );
}
