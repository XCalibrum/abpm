// SPDX-License-Identifier: LicenseRef-ABPM
import { Info } from "lucide-react";
import { useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useT } from "@/shared/i18n";
import { LAYER_TOP } from "./modalLayer";

const WIDTH = 256;
const MARGIN = 8;

/**
 * Ikona informacji z podpowiedzią: pokazuje się po najechaniu, po fokusie z klawiatury i po dotknięciu (telefon).
 * Zastępuje przypisy pod polami, które zajmowały miejsce na stałe. Podpowiedź zostaje w granicach okna.
 */
export function InfoTip({ text, label }: { text: string; label?: string }) {
  const t = useT();
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const [hover, setHover] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const open = hover || pinned;
  useLayoutEffect(() => {
    if (!open || !button.current) return;
    const r = button.current.getBoundingClientRect();
    const width = Math.min(WIDTH, window.innerWidth - 2 * MARGIN);
    setPos({ left: Math.max(MARGIN, Math.min(r.left, window.innerWidth - width - MARGIN)), top: r.bottom + 4 });
  }, [open]);
  const close = () => {
    setHover(false);
    setPinned(false);
  };
  return (
    <span className="inline-flex" onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      <button
        ref={button}
        type="button"
        aria-label={label ?? t("info.more")}
        aria-describedby={open ? id : undefined}
        aria-expanded={open}
        onClick={() => setPinned((p) => !p)}
        onFocus={() => setHover(true)}
        onBlur={close}
        onKeyDown={(e) => e.key === "Escape" && close()}
        className="grid h-6 w-6 place-items-center rounded text-muted hover:bg-raised hover:text-text"
      >
        <Info size={14} aria-hidden />
      </button>
      {/* w body, bo okno modalne przesuwa się przez transform: „fixed” liczyłby się od okna i byłby przycięty */}
      {open &&
        createPortal(
        <span role="tooltip" id={id} style={{ zIndex: LAYER_TOP, left: pos?.left ?? 0, top: pos?.top ?? 0, width: `min(${WIDTH}px, calc(100vw - ${2 * MARGIN}px))` }} className="fixed rounded-md border border-border bg-surface p-2 text-xs font-normal normal-case text-text shadow-lg">
          {text}
        </span>,
          document.body,
        )}
    </span>
  );
}
