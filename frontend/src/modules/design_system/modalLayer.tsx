// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Zarządca warstw okien (M78): okno otwarte z okna zawsze leży NAD nim. Każde otwarte okno wchodzi na stos
 * i dostaje `z-index` = `LAYER_BASE + LAYER_STEP × pozycja`; wrapper `ModalLayer` tworzy kontekst nakładania,
 * więc wewnętrzne klasy overlay/content (z-40/z-50) liczą się tylko względem własnego okna. Podpowiedzi,
 * toasty i wskaźnik postępu stoją ponad całym stosem (`LAYER_TOP`). Esc zamyka tylko najwyższe okno (Radix).
 */
import { forwardRef, useId, useLayoutEffect, useSyncExternalStore, type HTMLAttributes, type ReactNode } from "react";

export const LAYER_BASE = 100;
export const LAYER_STEP = 10;
/** Ponad każdym oknem: dymki (FieldHint), wskaźnik postępu, toasty, przeciąganie. */
export const LAYER_TOP = 2000;

const stack: string[] = [];
const listeners = new Set<() => void>();
let version = 0;

const emit = () => {
  version += 1;
  listeners.forEach((l) => l());
};
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => {
    listeners.delete(l);
  };
};

/** Liczba aktualnie otwartych okien (testy, diagnostyka). */
export const openModalCount = (): number => stack.length;

/** Rejestruje okno na stosie na czas `open`; zwraca jego głębokość (0 = pierwsze) i `z-index`. */
export function useModalLayer(open = true): { depth: number; zIndex: number } {
  const id = useId();
  useSyncExternalStore(subscribe, () => version);
  useLayoutEffect(() => {
    if (!open) return;
    stack.push(id);
    emit();
    return () => {
      const i = stack.indexOf(id);
      if (i >= 0) stack.splice(i, 1);
      emit();
    };
  }, [open, id]);
  const at = stack.indexOf(id);
  const depth = at >= 0 ? at : stack.length;
  return { depth, zIndex: LAYER_BASE + LAYER_STEP * depth };
}

/** Opakowanie treści `Dialog.Portal` (overlay + content): nadaje całemu oknu warstwę ze stosu. */
export const ModalLayer = forwardRef<HTMLDivElement, { children: ReactNode } & HTMLAttributes<HTMLDivElement>>(function ModalLayer({ children, style, ...rest }, ref) {
  const { depth, zIndex } = useModalLayer(true);
  return (
    <div ref={ref} {...rest} data-modal-layer={depth} style={{ ...style, position: "relative", zIndex }}>
      {children}
    </div>
  );
});
