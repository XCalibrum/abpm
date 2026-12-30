// SPDX-License-Identifier: LicenseRef-ABPM
/** Wyróżnienie pól wypełnionych przez agenta. Po etykiecie w treści ekranu, więc działa z każdą kontrolką. */

const ATTR = "data-agent-filled";

const same = (text: string | null | undefined, label: string) => (text ?? "").replace(/\s*\*$/, "").trim() === label;

/** Kontener pola, do którego należy etykieta: razem z samą kontrolką, a nie tylko napis. */
function boxOf(el: Element): Element {
  const parent = el.parentElement;
  if (!parent) return el;
  if (el.tagName === "SPAN" && el.id.endsWith("-label")) return parent.parentElement ?? parent;
  if (el.tagName === "LABEL" && parent.tagName === "SPAN" && parent.nextElementSibling) return parent.parentElement ?? parent;
  return el.tagName === "LABEL" || el.tagName === "LEGEND" ? parent : el;
}

export function clearMarks(): void {
  document.querySelectorAll(`[${ATTR}]`).forEach((el) => el.removeAttribute(ATTR));
}

export function markFields(labels: string[]): void {
  clearMarks();
  if (!labels.length) return;
  const root = document.querySelector("main") ?? document.body;
  for (const label of labels) {
    const found = new Set<Element>();
    root.querySelectorAll('label, legend, span[id$="-label"]').forEach((el) => same(el.textContent, label) && found.add(boxOf(el)));
    root.querySelectorAll("[aria-label]").forEach((el) => {
      const name = el.getAttribute("aria-label") ?? "";
      // sekcja (karta) o tej samej nazwie co pole nie jest polem
      if (el.tagName !== "SECTION" && (name === label || name.endsWith(`: ${label}`)) && el.tagName !== "INPUT") found.add(el);
    });
    // przyciski pomocnicze pola („Tłumaczenia: Opis”) siedzą w jego ramce: wyróżniamy ją, nie każdy z osobna
    const all = [...found];
    all.forEach((el) => !all.some((o) => o !== el && o.contains(el)) && el.setAttribute(ATTR, ""));
  }
}
