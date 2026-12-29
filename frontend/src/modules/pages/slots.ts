// SPDX-License-Identifier: LicenseRef-ABPM
/** Terminy kalendarza jako napisy ISO czasu lokalnego (`RRRR-MM-DDTGG:MM`), tak jak w polach rekordów. */

export interface Busy {
  id: string;
  start: string;
  end: string;
  lines: { key: string; label: string; value: unknown }[];
}
export interface Slot {
  start: string;
  end: string;
}

const two = (n: number) => String(n).padStart(2, "0");
export const dayKey = (d: Date) => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
export const stamp = (d: Date) => `${dayKey(d)}T${two(d.getHours())}:${two(d.getMinutes())}`;
export const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/** Dni widoku: tydzień od poniedziałku (bez weekendu przy dniach roboczych) albo jeden dzień. */
export function viewDays(anchor: Date, view: "week" | "day", weekdays: "workdays" | "all"): Date[] {
  if (view === "day") return [addDays(anchor, 0)];
  const monday = addDays(anchor, -((anchor.getDay() + 6) % 7));
  return Array.from({ length: weekdays === "all" ? 7 : 5 }, (_, i) => addDays(monday, i));
}

export function daySlots(day: Date, from: number, to: number, minutes: number): Slot[] {
  const at = (total: number) => stamp(new Date(day.getFullYear(), day.getMonth(), day.getDate(), 0, total));
  const out: Slot[] = [];
  for (let m = from * 60; m + minutes <= to * 60; m += minutes) out.push({ start: at(m), end: at(m + minutes) });
  return out;
}

/** Zajęty termin nakładający się z przedziałem (bez końca przedziału, jak na serwerze). Rekord bez godziny końca
 *  zajmuje tylko swój początek. */
export function busyIn(items: Busy[], slot: Slot): Busy | undefined {
  return items.find((i) => (i.end ? i.start < slot.end && i.end > slot.start : i.start >= slot.start && i.start < slot.end));
}

/** Pole z samą datą: oba dni włącznie. */
export function busyDay(items: Busy[], day: string): Busy | undefined {
  return items.find((i) => i.start.slice(0, 10) <= day && (i.end || i.start).slice(0, 10) >= day);
}

/**
 * Wybór po kliknięciu wolnego terminu: pierwszy klik zaznacza jeden termin, klik w późniejszy tego samego dnia
 * wydłuża zaznaczenie (gdy po drodze wszystko wolne), klik w zaznaczony początek czyści.
 */
export function pick(slots: Slot[], free: (s: Slot) => boolean, selected: Slot | null, clicked: Slot): Slot | null {
  if (selected && clicked.start === selected.start) return null;
  if (selected && selected.start.slice(0, 10) === clicked.start.slice(0, 10) && clicked.start >= selected.end) {
    const between = slots.filter((s) => s.start >= selected.start && s.end <= clicked.end);
    if (between.every(free)) return { start: selected.start, end: clicked.end };
  }
  return clicked;
}
