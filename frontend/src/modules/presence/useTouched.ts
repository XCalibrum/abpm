// SPDX-License-Identifier: LicenseRef-ABPM
import { useMemo, useRef } from "react";

/**
 * Czy na ekranie coś już zmieniano (klik, pisanie, przeciąganie). Wtedy cudza wersja nie podmienia formularza.
 * `props` rozkłada się na element obejmujący formularz.
 */
export function useTouched() {
  const touched = useRef(false);
  return useMemo(() => {
    const mark = () => {
      touched.current = true;
    };
    return {
      dirty: () => touched.current,
      reset: () => {
        touched.current = false;
      },
      props: { onPointerDownCapture: mark, onKeyDownCapture: mark, onInputCapture: mark, onDropCapture: mark, onPasteCapture: mark },
    };
  }, []);
}
