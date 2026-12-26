// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useMemo, useRef, useState } from "react";
import { ApiError, humanMessage } from "@/shared/api";
import { useElementLive } from "@/shared/live";

export interface VersionedOptions<T> {
  /** rodzaj elementu w zdarzeniach `element.changed` */
  kind: string;
  /** `null` = nowy element, nie ma czego śledzić */
  id: string | null;
  /** świeży stan z serwera */
  load: () => Promise<T>;
  /** wersja treści, którą zapis podmienia (`revision` z odpowiedzi) */
  revision?: (value: T) => string | undefined;
  /** pokaż wczytany stan na ekranie */
  adopt: (value: T) => void;
  /** czy na ekranie jest coś niezapisanego, czego cudza wersja nie może podmienić */
  dirty: () => boolean;
  /** ta sama wersja treści, zmieniło się coś obok (publikacja, widoczność) */
  same?: (value: T) => void;
  onError?: (message: string) => void;
}

const ownRevision = (value: unknown) => (value as { revision?: string } | null)?.revision;

/**
 * Konflikt zapisu i odświeżanie jednego elementu. Zapisy idą po kolei, każdy z wersją z odpowiedzi poprzedniego,
 * więc własne szybkie zapisy się nie zderzają. Serwer odrzuca zapis z nieaktualnej wersji (`conflict`). Cudza zmiana
 * pojawia się od razu, chyba że `dirty()` mówi, że na ekranie są niezapisane dane (`stale`).
 */
export function useVersioned<T>(options: VersionedOptions<T>) {
  const opts = useRef(options);
  opts.current = options;
  const [conflict, setConflict] = useState(false);
  const [stale, setStale] = useState(false);
  /** rośnie, gdy ekran wczytał cudzą wersję: części z własnym stanem zakładają się od nowa */
  const [epoch, setEpoch] = useState(0);
  /** wersja, na której stoją zmiany na ekranie */
  const base = useRef<string | undefined>(undefined);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const writing = useRef(0);
  const conflicted = useRef(false);
  const asked = useRef(0);

  const rev = useCallback((value: T) => (opts.current.revision ?? ownRevision)(value), []);
  const settled = useCallback(() => {
    conflicted.current = false;
    setConflict(false);
    setStale(false);
  }, []);
  /** Ekran pokazuje ten stan (pierwsze wczytanie albo zmiana zrobiona z tego ekranu). */
  const seen = useCallback(
    (value: T) => {
      base.current = rev(value);
      settled();
    },
    [rev, settled],
  );

  /** Zapis w kolejce. `run` dostaje `?base=…` (albo pusty tekst). `null` = ktoś zmienił element w międzyczasie. */
  const write = useCallback(
    <R>(run: (query: string) => Promise<R>): Promise<R | null> => {
      writing.current += 1;
      const next = queue.current.then(async () => {
        try {
          const saved = await run(base.current ? `?base=${base.current}` : "");
          // odpowiedź bez wersji (np. 204) nie zmienia tego, na czym stoimy
          base.current = rev(saved as unknown as T) ?? base.current;
          settled();
          return saved;
        } catch (e) {
          if (!(e instanceof ApiError && e.code.endsWith(".stale"))) throw e;
          conflicted.current = true;
          setConflict(true);
          return null;
        } finally {
          writing.current -= 1;
        }
      });
      queue.current = next.catch(() => undefined);
      return next;
    },
    [rev, settled],
  );

  /** Świeży stan; `null` przy błędzie albo gdy w międzyczasie poszło nowsze pytanie. */
  const fetchFresh = useCallback(async () => {
    const mine = ++asked.current;
    try {
      const fresh = await opts.current.load();
      return mine === asked.current ? fresh : null;
    } catch (e) {
      if (mine === asked.current) opts.current.onError?.(humanMessage(e));
      return null;
    }
  }, []);

  /** „Zapisz mimo to”: następny zapis staje na najnowszej wersji. */
  const rebase = useCallback(async () => {
    const fresh = await fetchFresh();
    if (fresh) seen(fresh);
    return fresh;
  }, [fetchFresh, seen]);

  /** „Wczytaj nową wersję”: porzuca zmiany z ekranu i pokazuje cudze. */
  const reload = useCallback(async () => {
    const fresh = await fetchFresh();
    if (!fresh) return null;
    seen(fresh);
    opts.current.adopt(fresh);
    setEpoch((n) => n + 1);
    return fresh;
  }, [fetchFresh, seen]);

  useElementLive(options.kind, options.id ?? "-", () => {
    if (!opts.current.id) return;
    void (async () => {
      await queue.current;
      const fresh = await fetchFresh();
      if (!fresh || writing.current > 0 || base.current === undefined) return;
      if (rev(fresh) === base.current) opts.current.same?.(fresh);
      else if (conflicted.current || opts.current.dirty()) setStale(true);
      else {
        seen(fresh);
        opts.current.adopt(fresh);
        setEpoch((n) => n + 1);
      }
    })();
  });

  const settle = useCallback(() => queue.current, []);
  return useMemo(() => ({ conflict, stale, epoch, seen, write, rebase, reload, settle }), [conflict, stale, epoch, seen, write, rebase, reload, settle]);
}

/** Kursor w polu tekstowym: użytkownik może mieć tam tekst, którego jeszcze nie zapisał. */
export function typingNow(): boolean {
  const el = document.activeElement;
  if (!(el instanceof HTMLElement)) return false;
  if (el instanceof HTMLTextAreaElement || el.isContentEditable || el.getAttribute("contenteditable") === "true") return true;
  return el instanceof HTMLInputElement && !["checkbox", "radio", "button", "submit", "file", "range", "color"].includes(el.type);
}
