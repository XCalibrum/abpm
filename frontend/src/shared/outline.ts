// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Treść ekranu tak, jak widzi ją człowiek (sekcje, etykiety z wartościami, wiersze tabel), dla czatu na ekranie.
 * Bez haseł i pól oznaczonych `data-private`: tego agent nie dostaje.
 */

const MAX = 18_000;
const SKIP = new Set(["SCRIPT", "STYLE", "SVG", "NAV", "IMG", "IFRAME", "CANVAS"]);
const SECRET = /has(ł|l)o|password|token|secret|sekret|klucz api|api key/i;

const clean = (s: string | null | undefined) => (s ?? "").replace(/\s+/g, " ").trim();

function nameOf(el: Element): string {
  const own = el.getAttribute("aria-label");
  if (own) return own;
  const labels = (el as HTMLInputElement).labels;
  return clean(labels?.[0]?.textContent);
}

export function outline(root: Element | null = document.querySelector("main")): string {
  const lines: string[] = [];
  let line = "";
  let size = 0;
  const flush = () => {
    const text = clean(line);
    line = "";
    if (text && size <= MAX) {
      lines.push(text);
      size += text.length + 1;
    }
  };
  const walk = (node: Node): void => {
    if (size > MAX) return;
    if (node.nodeType === Node.TEXT_NODE) {
      line += node.textContent ?? "";
      return;
    }
    if (!(node instanceof Element)) return;
    const tag = node.tagName.toUpperCase();
    if (SKIP.has(tag) || node.hasAttribute("data-private") || node.getAttribute("role") === "dialog" || node.getAttribute("aria-hidden") === "true") return;
    if (tag === "LABEL" && (node as HTMLLabelElement).control) return; // etykieta trafia do wiersza z wartością
    if (tag === "INPUT" || tag === "TEXTAREA") {
      const input = node as HTMLInputElement;
      const name = nameOf(input);
      if (["password", "hidden", "file"].includes(input.type) || SECRET.test(name)) return;
      flush();
      const value = input.type === "checkbox" || input.type === "radio" ? (input.checked ? "tak" : "nie") : input.value;
      line = `${name}: ${value}`;
      flush();
      return;
    }
    const role = node.getAttribute("role");
    if (role === "switch") {
      flush();
      line = `${nameOf(node)}: ${node.getAttribute("aria-checked") === "true" ? "tak" : "nie"}`;
      flush();
      return;
    }
    if (role === "radiogroup" || role === "tablist") {
      flush();
      const on = node.querySelector('[aria-checked="true"], [aria-selected="true"]');
      line = `${nameOf(node)}: ${clean(on?.getAttribute("aria-label") ?? on?.textContent)}`;
      flush();
      return;
    }
    if (tag === "BUTTON") return; // działania, nie treść
    if (tag === "TR") {
      flush();
      line = [...node.children].map((c) => clean(c.textContent)).filter(Boolean).join(" | ");
      flush();
      return;
    }
    const section = tag === "SECTION" ? node.getAttribute("aria-label") : null;
    if (section) {
      flush();
      line = `## ${section}`;
      flush();
    }
    const block = /^(DIV|P|LI|SECTION|HEADER|H[1-6]|UL|OL|TABLE|FORM|PRE)$/.test(tag);
    if (block) flush();
    // nagłówek karty powtarzałby tytuł sekcji
    for (const child of node.childNodes) if (!(section && child instanceof Element && child.tagName === "HEADER")) walk(child);
    if (block) flush();
  };
  if (root) walk(root);
  flush();
  return lines.join("\n").slice(0, MAX);
}
