// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { cn } from "@/shared/cn";

/** Margines od krawędzi okna, poniżej którego panel jest dosuwany do środka. */
const EDGE = 8;

/**
 * Małe menu przy przycisku (widoki listy, kolumny). Otwiera się pod przyciskiem, zamyka po kliknięciu poza nim
 * i po Esc. Na wąskim ekranie dosuwa się tak, żeby nie wyjść poza okno. Zawartość dostaje `close`.
 */
export function Popover({ label, title, className, trigger, children }: { label: string; title?: string; className?: string; trigger: ReactNode; children: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const id = useId();
  const close = () => {
    setOpen(false);
    button.current?.focus();
  };
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  useLayoutEffect(() => {
    const el = panel.current;
    if (!open || !el) return;
    el.style.transform = "";
    const { left, right } = el.getBoundingClientRect();
    const shift = left < EDGE ? EDGE - left : right > window.innerWidth - EDGE ? window.innerWidth - EDGE - right : 0;
    if (shift) el.style.transform = `translateX(${shift}px)`;
  });
  return (
    <div ref={root} className="relative shrink-0">
      <button
        ref={button}
        type="button"
        aria-label={label}
        title={title ?? label}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => setOpen(!open)}
        className={cn("flex h-full min-h-[2.125rem] max-w-full items-center gap-1.5 rounded-md border border-field px-2.5 py-1.5 text-sm text-muted hover:text-text", className)}
      >
        {trigger}
      </button>
      {open && (
        <div ref={panel} id={id} role="dialog" aria-label={label} className="absolute right-0 top-full z-30 mt-1 w-64 max-w-[calc(100vw-1rem)] space-y-1 rounded-lg border border-border bg-surface p-2 text-sm shadow-glow">
          {children(close)}
        </div>
      )}
    </div>
  );
}
