// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState, type CSSProperties } from "react";

/** Niżej lista przestaje być użyteczna: wtedy woli wystawać poza ekran. */
const MIN = 240;
const GAP = 16;

/**
 * Wysokość palety komponentów, która sama nie wydłuża strony: bierze wolne miejsce na ekranie (przy krótkim płótnie
 * tyle, żeby strona nie dostała drugiego paska przewijania, przy długim cały widoczny ekran).
 */
export function usePaletteHeight(palette: HTMLElement | null, canvas: HTMLElement | null): CSSProperties {
  const [height, setHeight] = useState<number | null>(null);
  useEffect(() => {
    const main = palette?.closest("main");
    const content = main?.firstElementChild;
    const grid = palette?.parentElement;
    if (!palette || !canvas || !main || !content || !grid) return;
    const measure = () => {
      const view = main.getBoundingClientRect();
      const box = grid.getBoundingClientRect();
      // to, co stoi pod edytorem (dół karty, informacje, dolny margines ekranu)
      const below = content.getBoundingClientRect().bottom - box.bottom + parseFloat(getComputedStyle(main).paddingBottom || "0");
      const fits = main.clientHeight - (box.top - view.top + main.scrollTop) - below;
      const visible = view.bottom - palette.getBoundingClientRect().top - GAP;
      setHeight(Math.max(MIN, Math.floor(Math.min(visible, Math.max(canvas.offsetHeight, fits)))));
    };
    measure();
    main.addEventListener("scroll", measure, { passive: true });
    window.addEventListener("resize", measure);
    const watch = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    [main, content, canvas].forEach((el) => watch?.observe(el));
    return () => {
      main.removeEventListener("scroll", measure);
      window.removeEventListener("resize", measure);
      watch?.disconnect();
    };
  }, [palette, canvas]);
  return (height === null ? {} : { "--palette-max": `${height}px` }) as CSSProperties;
}
