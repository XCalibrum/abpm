// SPDX-License-Identifier: LicenseRef-ABPM
/** Pola, do których można dyktować, i wstawianie tekstu tak, żeby React i edytor to zauważyły. */

const TEXT_INPUTS = new Set(["", "text", "search"]);

export function dictationField(target: EventTarget | null): HTMLElement | null {
  if (!(target instanceof HTMLElement) || target.closest("[data-novoice]")) return null;
  if (target instanceof HTMLTextAreaElement) return target.readOnly || target.disabled ? null : target;
  if (target instanceof HTMLInputElement) {
    const type = (target.getAttribute("type") ?? "").toLowerCase();
    return !TEXT_INPUTS.has(type) || target.readOnly || target.disabled || target.autocomplete.includes("username") ? null : target;
  }
  return target.getAttribute("contenteditable") === "true" ? target : null;
}

export function insertText(field: HTMLElement, text: string): boolean {
  if (!field.isConnected || !text) return false;
  field.focus();
  const input = field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement ? field : null;
  const start = input?.selectionStart ?? input?.value.length ?? 0;
  const before = input ? input.value.slice(0, start) : (window.getSelection()?.anchorNode?.textContent ?? "").slice(0, window.getSelection()?.anchorOffset ?? 0);
  const value = before && !/\s$/.test(before) ? ` ${text}` : text;
  if (typeof document.execCommand === "function" && document.execCommand("insertText", false, value)) return true;
  if (!input) return false;
  const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input) as object, "value")?.set;
  setter?.call(input, before + value + input.value.slice(input.selectionEnd ?? start));
  input.dispatchEvent(new Event("input", { bubbles: true }));
  return true;
}
