// SPDX-License-Identifier: LicenseRef-ABPM
/** Listy zależne, typ obiektu i przejścia wartości w przeglądarce. Te same reguły ma serwer (`objects/values.py`). */
import type { Values } from "@/modules/forms";
import type { ObjectField } from "./ObjectsPage";

/** Wartości dozwolone dla pola przy tych danych (`null` = wszystkie). Pole sterujące spoza formularza nie zawęża. */
export function allowedValues(fields: ObjectField[], values: Values, key: string): Set<string> | null {
  const field = fields.find((f) => f.key === key);
  if (!field) return null;
  let out: Set<string> | null = null;
  const ctrl = field.controlled_by;
  if (ctrl && fields.some((f) => f.key === ctrl) && field.dependency && Object.keys(field.dependency).length) {
    const source = values[ctrl];
    out = new Set(typeof source === "string" ? (field.dependency[source] ?? []) : []);
  }
  for (const kind of fields) {
    if (!kind.record_type) continue;
    const chosen = values[kind.key];
    const narrowed = typeof chosen === "string" ? kind.type_values?.[chosen]?.[key] : undefined;
    if (narrowed) out = new Set(out ? narrowed.filter((v) => out!.has(v)) : narrowed);
  }
  return out;
}

/** Wartości, na które wolno zmienić pole (`null` = dowolne). `before` to wartość z zapisanego rekordu. */
function reachable(field: ObjectField, before: unknown): Set<string> | null {
  const flow = field.transitions;
  if (!flow?.edges.length) return null;
  if (typeof before !== "string" || !before) return flow.start?.length ? new Set(flow.start) : null;
  return new Set([before, ...flow.edges.filter((e) => e.source === before).map((e) => e.target)]);
}

/**
 * Pola z opcjami zawężonymi do tego, co serwer przyjmie. `original` to zapisane wartości rekordu (`{}` dla nowego),
 * bez niego przejść nie widać w wyborze (pilnuje ich serwer). Wartość już zapisana zostaje na liście.
 */
export function narrowFields(fields: ObjectField[], values: Values, original?: Values): ObjectField[] {
  return fields.map((field) => {
    if (field.type !== "choice" && field.type !== "multi") return field;
    const allowed = allowedValues(fields, values, field.key);
    const next = original ? reachable(field, original[field.key]) : null;
    if (!allowed && !next) return field;
    const saved = original?.[field.key];
    const kept = new Set(Array.isArray(saved) ? saved.map(String) : saved ? [String(saved)] : []);
    const now = values[field.key];
    const options = field.options.filter((o) => {
      const unchanged = kept.has(o.key) && (Array.isArray(now) ? now.includes(o.key) : now === o.key);
      return unchanged || ((!allowed || allowed.has(o.key)) && (!next || next.has(o.key)));
    });
    // bez żadnej opcji do wybrania nie ma czego wymagać
    return { ...field, options, required: field.required && !(allowed && allowed.size === 0) };
  });
}

/** Po zmianie pola sterującego albo typu czyści wartości zależne, które przestały pasować. */
export function pruneValues(fields: ObjectField[], before: Values, after: Values): Values {
  let out = after;
  const changed = new Set(Object.keys({ ...before, ...after }).filter((k) => before[k] !== after[k]));
  // każdy obieg przechodzi o jedno ogniwo łańcucha dalej
  for (let round = 0; round < fields.length && changed.size; round++) {
    let moved = false;
    for (const field of fields) {
      const watched = [field.controlled_by, ...fields.filter((f) => f.record_type).map((f) => f.key)];
      if (!watched.some((k) => k && changed.has(k))) continue;
      const value = out[field.key];
      if (value === undefined || value === null || value === "") continue;
      const allowed = allowedValues(fields, out, field.key);
      if (!allowed) continue;
      const next = Array.isArray(value) ? value.filter((v) => allowed.has(String(v))) : allowed.has(String(value)) ? value : "";
      if (Array.isArray(value) ? (next as unknown[]).length === value.length : next === value) continue;
      out = { ...out, [field.key]: next as Values[string] };
      changed.add(field.key);
      moved = true;
    }
    if (!moved) break;
  }
  return out;
}

/** Czy `field` może być sterowane przez `ctrl` bez pętli. */
export function canControl(fields: ObjectField[], field: ObjectField, ctrl: ObjectField): boolean {
  if (ctrl.type !== "choice" || ctrl.key === field.key) return false;
  const seen = new Set<string>();
  let current: ObjectField | undefined = ctrl;
  while (current?.controlled_by && !seen.has(current.key)) {
    if (current.controlled_by === field.key) return false;
    seen.add(current.key);
    current = fields.find((f) => f.key === current!.controlled_by);
  }
  return true;
}
