// SPDX-License-Identifier: LicenseRef-ABPM
import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { Button } from "@/modules/design_system";
import { UNREACHABLE_EVENT } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { liveClient } from "@/shared/live";
import { LoginOctopus } from "./LoginOctopus";
import { StyledBackdrop } from "./StyledBackdrop";

/** drugie sprawdzenie przed pokazaniem przerwy: pojedynczy zgubiony pakiet nie zasłania aplikacji */
export const CONFIRM_MS = 1000;
/** jak często sprawdzamy, czy serwer wrócił */
export const PROBE_MS = 3000;

async function healthy(): Promise<boolean> {
  try {
    return (await fetch("/api/health", { cache: "no-store", signal: AbortSignal.timeout(5000) })).ok;
  } catch {
    return false;
  }
}

/**
 * Jeden widok „Przerwa techniczna” dla całej aplikacji, gdy API nie odpowiada. Leży nad ekranem (adres i wpisane
 * dane zostają), sam sprawdza `/api/health` i znika po powrocie serwera. Ekran, na którym użytkownik nic nie
 * zmieniał, jest wtedy budowany od nowa, żeby nie zostały na nim błędy wczytywania.
 */
export function ServerGuard({ children }: { children: ReactNode }) {
  const t = useT();
  const { pathname } = useLocation();
  const [down, setDown] = useState(false);
  const [generation, setGeneration] = useState(0);
  const content = useRef<HTMLDivElement>(null);
  /** na tym ekranie jest coś, czego przebudowa by nie odtworzyła */
  const touched = useRef(false);
  const checking = useRef(false);
  /** kiosk ma własny komunikat o braku sieci i sam wraca */
  const kiosk = useRef(false);
  kiosk.current = pathname.startsWith("/kiosk/");
  const timer = useRef<number>();

  useEffect(() => {
    touched.current = false;
  }, [pathname]);

  const probe = useCallback(async (failures: number) => {
    window.clearTimeout(timer.current);
    const ok = await healthy();
    if (!checking.current) return;
    if (ok) {
      checking.current = false;
      if (failures >= 2) {
        setDown(false);
        if (!touched.current) setGeneration((g) => g + 1);
        liveClient.reconnect();
      }
      return;
    }
    if (failures >= 1) setDown(true);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void probe(failures + 1), failures === 0 ? CONFIRM_MS : PROBE_MS);
  }, []);

  useEffect(() => {
    const onUnreachable = (e: Event) => {
      if ((e as CustomEvent<{ write: boolean }>).detail.write) touched.current = true;
      if (checking.current || kiosk.current) return;
      checking.current = true;
      void probe(0);
    };
    window.addEventListener(UNREACHABLE_EVENT, onUnreachable);
    return () => {
      window.removeEventListener(UNREACHABLE_EVENT, onUnreachable);
      window.clearTimeout(timer.current);
      checking.current = false;
    };
  }, [probe]);

  useEffect(() => {
    content.current?.toggleAttribute("inert", down);
  }, [down]);

  const touch = () => {
    touched.current = true;
  };

  return (
    <>
      <div
        ref={content}
        className="contents"
        onInputCapture={touch}
        onChangeCapture={touch}
        onDropCapture={touch}
        // przesuwanie bloczków na kanwie nie daje zdarzeń pól
        onPointerDownCapture={(e) => {
          if ((e.target as Element).closest(".react-flow")) touch();
        }}
      >
        <Fragment key={generation}>{children}</Fragment>
      </div>
      {down && (
        <main role="alertdialog" aria-modal="true" aria-labelledby="maintenance-title" aria-describedby="maintenance-text" className="fixed inset-0 z-[3000] grid place-items-center overflow-hidden bg-bg p-4">
          <StyledBackdrop dusk />
          <div className="relative z-10 flex w-full max-w-md flex-col items-center gap-3 rounded-2xl border border-border bg-surface p-8 text-center shadow-2xl">
            <LoginOctopus mood="look-down" className="w-48" />
            <h1 id="maintenance-title" className="text-xl font-semibold">
              {t("maintenance.title")}
            </h1>
            <p id="maintenance-text" className="text-sm text-muted">
              {t("maintenance.text")}
            </p>
            <Button onClick={() => void probe(2)}>
              {t("maintenance.retry")}
            </Button>
          </div>
        </main>
      )}
    </>
  );
}
