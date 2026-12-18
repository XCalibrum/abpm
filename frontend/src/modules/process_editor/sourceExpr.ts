// SPDX-License-Identifier: LicenseRef-ABPM
import { allFields } from "@/modules/forms";
import type { ProcessSpec, Rule, Step } from "./processApi";

/**
 * Wyrażenia źródeł wartości (format specyfikacji i narzędzi budowniczego, w UI nigdy nie pokazywany):
 * `input:` parametr procesu albo ścieżka w danych zdarzenia, `step:` cały wynik kroku, `field:krok.pole` pole formularza,
 * `data:krok.ścieżka` dane agenta, `tool:krok.operacja.ścieżka` odpowiedź narzędzia, `row:kolumna` kolumna wiersza,
 * `const:tekst` stała, `system:nazwa` dane przebiegu.
 */
export type SourcePick =
  | { kind: "input"; path: string }
  | { kind: "result"; step: string }
  | { kind: "field"; step: string; key: string }
  | { kind: "data"; step: string; path: string }
  | { kind: "tool"; step: string; operation: string; path: string }
  | { kind: "row"; column: string }
  | { kind: "const"; text: string }
  | { kind: "system"; name: string };

export function toExpr(p: SourcePick): string {
  switch (p.kind) {
    case "input":
      return `input:${p.path}`;
    case "result":
      return `step:${p.step}`;
    case "field":
      return `field:${p.step}.${p.key}`;
    case "data":
      return `data:${p.step}${p.path ? `.${p.path}` : ""}`;
    case "tool":
      return `tool:${p.step}.${p.operation}${p.path ? `.${p.path}` : ""}`;
    case "row":
      return `row:${p.column}`;
    case "const":
      return `const:${p.text}`;
    case "system":
      return `system:${p.name}`;
  }
}

/** Wyrażenie na wybór. `null` dla pustego albo niestandardowego (np. szablon `tpl:`). */
export function parseExpr(expr: string): SourcePick | null {
  if (!expr) return null;
  const at = expr.indexOf(":");
  if (at < 0) return { kind: "const", text: expr };
  const kind = expr.slice(0, at);
  const rest = expr.slice(at + 1);
  const [head = "", ...tail] = rest.split(".");
  switch (kind) {
    case "input":
      return { kind: "input", path: rest };
    case "step":
      return { kind: "result", step: rest };
    case "field":
      return tail.length ? { kind: "field", step: head, key: tail.join(".") } : null;
    case "data":
      return { kind: "data", step: head, path: tail.join(".") };
    case "tool":
      return tail.length ? { kind: "tool", step: head, operation: tail[0]!, path: tail.slice(1).join(".") } : null;
    case "row":
      return { kind: "row", column: rest };
    case "const":
      return { kind: "const", text: rest };
    case "system":
      return { kind: "system", name: rest };
    default:
      return null;
  }
}

/** Segment ścieżki po ludzku: numer pozycji listy liczony od 1. */
const segment = (s: string) => (/^\d+$/.test(s) ? `#${Number(s) + 1}` : s);
export const pathLabel = (path: string): string[] => (path ? path.split(".").map(segment) : []);

type T = (key: string, params?: Record<string, string | number>) => string;

/** Krok, którego dotyczy wyrażenie (także niestandardowe), do opisu „Wartość z kroku X”. */
function stepOfExpr(expr: string, spec: ProcessSpec): Step | undefined {
  for (const m of expr.matchAll(/(?:step|field|data|tool):([\w-]+)/g)) {
    const hit = spec.steps.find((s) => s.id === m[1]);
    if (hit) return hit;
  }
  return undefined;
}

/**
 * Czytelny opis wyboru: „Weryfikacja klienta > NIP”, „Start > Numer zamówienia”, „Stała: PL”.
 * Wyrażenie nie jest nigdzie pokazywane: wyrażenie bez opisu dostaje „Wartość z kroku X (ścieżka niestandardowa)”.
 */
/** Nazwa danych kroku w opisie źródła: pętla, odczyt obiektu i usługa mają dane kroku, zadanie dane agenta. */
const dataLabel = (kind?: string) => (kind === "loop" ? "src.loop_data" : kind && kind !== "task" ? "src.step_data" : "src.agent_data");

export function describeSource(expr: string, spec: ProcessSpec, t: T): string {
  if (!expr) return t("src.none");
  const p = parseExpr(expr);
  const title = (id: string) => spec.steps.find((s) => s.id === id)?.title;
  const join = (parts: (string | undefined)[]) => parts.filter(Boolean).join(" > ");
  const custom = () => {
    const step = stepOfExpr(expr, spec);
    return step ? t("src.custom_step", { name: step.title }) : t("src.custom");
  };
  if (!p) return custom();
  switch (p.kind) {
    case "const":
      return t("src.const_value", { text: p.text });
    case "row":
      return t("src.row_value", { name: p.column });
    case "system":
      return `${t("form.source.system")} > ${t(`form.source.system.${p.name}`)}`;
    case "input": {
      const [key = "", ...rest] = p.path.split(".");
      const param = spec.inputs ? allFields(spec.inputs).find((f) => f.key === key) : undefined;
      return join([t("src.start"), param ? param.label : segment(key), ...rest.map(segment)]);
    }
    case "result": {
      const step = spec.steps.find((s) => s.id === p.step);
      return step ? join([step.title, t(step.kind === "object_read" ? "src.records" : "src.whole_result")]) : custom();
    }
    case "field": {
      const step = spec.steps.find((s) => s.id === p.step);
      if (!step) return custom();
      const f = step.form ? allFields(step.form).find((x) => x.key === p.key) : undefined;
      return join([step.title, f?.label ?? p.key]);
    }
    case "data":
      return title(p.step) ? join([title(p.step), t(dataLabel(spec.steps.find((s) => s.id === p.step)?.kind)), ...pathLabel(p.path)]) : custom();
    case "tool":
      return title(p.step) ? join([title(p.step), p.operation, ...pathLabel(p.path)]) : custom();
  }
}

const RULE_SIGNS: Record<Exclude<Rule["op"], "contains">, string> = { eq: "=", ne: "≠", gt: ">", gte: "≥", lt: "<", lte: "≤" };

export const opLabel = (op: Rule["op"], t: T): string => (op === "contains" ? t("process.gate.op_contains") : RULE_SIGNS[op]);

/** Krótki opis warunku na strzałce: „decyzja = odmowa” (ostatni człon opisu źródła). */
export function describeRule(rule: Rule, spec: ProcessSpec, t: T): string {
  const name = describeSource(rule.source, spec, t).split(" > ").pop();
  return `${name} ${opLabel(rule.op, t)} ${rule.value}`;
}
