// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useRef, useState } from "react";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";

export type AutoSaveState = "idle" | "pending" | "saving" | "saved" | "failed";

const DELAY = 400;
const NOT_TYPED = ["checkbox", "radio", "button", "submit", "file", "range", "color"];

/** Czy w tym elemencie się pisze (wartość jest gotowa dopiero po wyjściu z niego). */
const isTyped = (el: Element | null): boolean =>
  !!el && (el.tagName === "TEXTAREA" || (el as HTMLElement).isContentEditable || el.getAttribute("contenteditable") === "true" || (el.tagName === "INPUT" && !NOT_TYPED.includes((el as HTMLInputElement).type)));

/**
 * Zapis bez przycisku. `value` to wszystko, co trafia do zapisu (`null` = jeszcze się wczytuje); pierwsza
 * wartość jest stanem wyjściowym. Przełączniki i wybory zapisują się od razu, pole, w którym ktoś pisze,
 * dopiero po wyjściu z niego. Niezapisana zmiana idzie jeszcze przy opuszczaniu widoku.
 * `save` zwraca `false`, gdy się nie udało (błąd pokazuje sam).
 */
export function useAutoSave(value: unknown, save: () => unknown, delay = DELAY) {
  const key = value === null || value === undefined ? null : JSON.stringify(value);
  const [state, setState] = useState<AutoSaveState>("idle");
  const saveRef = useRef(save);
  saveRef.current = save;
  const latest = useRef(key);
  latest.current = key;
  const saved = useRef<string | null>(null);
  const running = useRef(false);
  const typed = useRef<Element | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>();

  const dirty = () => latest.current !== null && saved.current !== null && latest.current !== saved.current;
  const busyTyping = () => typed.current !== null && typed.current === document.activeElement && isTyped(typed.current);

  const run = useCallback(async () => {
    clearTimeout(timer.current);
    if (running.current || !dirty()) return;
    running.current = true;
    const sent = latest.current;
    setState("saving");
    let ok = false;
    try {
      ok = (await saveRef.current()) !== false;
    } catch {
      ok = false;
    }
    running.current = false;
    if (ok) saved.current = sent;
    // zmiana zrobiona w trakcie zapisu idzie zaraz po nim
    if (latest.current !== sent) {
      setState("pending");
      timer.current = setTimeout(() => void run(), delay);
    } else setState(ok ? "saved" : "failed");
  }, [delay]);

  const schedule = useCallback(() => {
    clearTimeout(timer.current);
    if (!dirty()) return;
    // pole może zniknąć bez zdarzenia fokusu (zamknięte okno, inna przeglądarka), więc zaglądamy ponownie
    if (busyTyping()) {
      timer.current = setTimeout(schedule, DELAY);
      return;
    }
    timer.current = setTimeout(() => void run(), delay);
  }, [run, delay]);

  useEffect(() => {
    if (key === null) {
      // wczytuje się (także inny element): następna wartość będzie nowym stanem wyjściowym
      clearTimeout(timer.current);
      saved.current = null;
      setState("idle");
      return;
    }
    if (saved.current === null) {
      saved.current = key;
      return;
    }
    if (key === saved.current) {
      clearTimeout(timer.current);
      setState((s) => (s === "idle" ? s : "saved"));
      return;
    }
    setState((s) => (s === "saving" ? s : "pending"));
    schedule();
  }, [key, schedule]);

  useEffect(() => {
    const input = (e: Event) => {
      typed.current = e.target as Element;
    };
    let after: ReturnType<typeof setTimeout>;
    // fokus przechodzi dalej dopiero po `focusout`, stąd odczekanie
    const left = () => {
      after = setTimeout(schedule, 0);
    };
    // Enter w polu jednowierszowym kończy pisanie (bez przycisku przeglądarka sama nie wysyła formularza)
    const enter = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || (e.target as Element).tagName !== "INPUT") return;
      typed.current = null;
      after = setTimeout(schedule, 0);
    };
    const unload = (e: BeforeUnloadEvent) => {
      if (dirty()) e.preventDefault();
    };
    document.addEventListener("input", input, true);
    document.addEventListener("focusout", left);
    // po zamknięciu okna pole znika bez `focusout`, ale fokus gdzieś wraca
    document.addEventListener("focusin", left);
    document.addEventListener("keydown", enter, true);
    window.addEventListener("beforeunload", unload);
    return () => {
      clearTimeout(after);
      clearTimeout(timer.current);
      document.removeEventListener("input", input, true);
      document.removeEventListener("focusout", left);
      document.removeEventListener("focusin", left);
      document.removeEventListener("keydown", enter, true);
      window.removeEventListener("beforeunload", unload);
      if (dirty() && !running.current) void saveRef.current();
    };
  }, [schedule]);

  /** `value` przyszło z serwera (cudza zmiana): to nowy stan wyjściowy, nie ma czego odsyłać */
  const accept = useCallback((next: unknown) => {
    saved.current = JSON.stringify(next);
  }, []);

  return { state, flush: run, accept };
}

export type AutoSave = ReturnType<typeof useAutoSave>;

/**
 * Nieudany zapis w nagłówku ekranu (zamiast „Anuluj” i „Zapisz”). Trwający i udany zapis pokazuje już maskotka
 * zapisu w rogu, ale błędu sprawdzonego w przeglądarce ona nie widzi.
 */
export function AutoSaveStatus({ state, onRetry }: { state: AutoSaveState; onRetry: () => void }) {
  const t = useT();
  if (state !== "failed") return null;
  return (
    <>
      <span role="status" className="self-center text-sm text-danger">
        {t("autosave.failed")}
      </span>
      <Button variant="ghost" onClick={onRetry}>
        {t("autosave.retry")}
      </Button>
    </>
  );
}
