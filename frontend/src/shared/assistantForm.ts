// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Zgłoszenie formularza czatowi na ekranie (etap 3): pola i funkcje zmiany. Agent wpisuje wartości tymi samymi
 * kontrolkami, co człowiek. Zapisuje człowiek, chyba że ekran sam zapisuje zmianę (`saves`). Pola tajne (`secret`)
 * zgłaszają samą nazwę i nie da się ich wypełnić.
 */
import { useEffect, useRef } from "react";
import { clearMarks, markFields } from "./agentMarks";
import { useAssistantView, type ApplyResult } from "./assistantView";
import { useT } from "./i18n";

export interface FormOption {
  value: string;
  label: string;
}

export interface AssistantField {
  key: string;
  label: string;
  type?: "text" | "choice" | "flag" | "number" | "date" | "multi";
  value: unknown;
  set: (value: never) => void;
  options?: FormOption[];
  secret?: boolean;
  required?: boolean;
  hint?: string;
}

export interface AssistantForm {
  fields: (AssistantField | false | null | undefined)[];
  /** ekran zapisuje zmianę od razu (bez przycisku „Zapisz” i szkicu) */
  saves?: boolean;
}

const MAX_VALUE = 8_000;
const MAX_OPTIONS = 100;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const short = (text: string, max: number) => (text.length > max ? text.slice(0, max) : text);

const typeOf = (f: AssistantField) => f.type ?? (f.options ? "choice" : typeof f.value === "boolean" ? "flag" : "text");

function describe(form: AssistantForm): Record<string, unknown> {
  return {
    saves: !!form.saves,
    fields: form.fields.filter((f): f is AssistantField => !!f).slice(0, 100).map((f) => {
      const raw = f.secret ? null : f.value;
      const value = raw === undefined || raw === null ? null : Array.isArray(raw) ? raw.map(String) : typeof raw === "object" ? JSON.stringify(raw) : raw;
      return {
        key: f.key,
        label: short(f.label, 200),
        type: typeOf(f),
        value: typeof value === "string" ? short(value, MAX_VALUE) : value,
        ...(typeof value === "string" && value.length > MAX_VALUE ? { cut: true } : {}),
        ...(f.options ? { options: f.options.slice(0, MAX_OPTIONS).map((o) => ({ value: o.value, label: short(o.label, 200) })), more: f.options.length > MAX_OPTIONS } : {}),
        ...(f.secret ? { secret: true } : {}),
        ...(f.required ? { required: true } : {}),
        ...(f.hint ? { hint: short(f.hint, 1000) } : {}),
      };
    }),
  };
}

export function useAssistantForm(form: AssistantForm | null): void {
  const t = useT();
  const ref = useRef(form);
  ref.current = form;
  const marked = useRef<string[]>([]);
  const find = (key: string) => ref.current?.fields.find((f): f is AssistantField => !!f && f.key === key);

  const write = async (key: string, value: unknown) => {
    const field = find(key);
    if (!field || field.secret) return false;
    field.set(value as never);
    await sleep(60);
    return true;
  };

  const apply = async (op: string, args: Record<string, unknown>): Promise<ApplyResult> => {
    const wanted = args.values as Record<string, unknown> | undefined;
    if (op !== "fill" || !wanted) return { ok: false, message: t("view.cannot") };
    // najpierw sprawdzamy wszystko: błąd w jednym nie zostawia formularza wypełnionego w połowie
    for (const key of Object.keys(wanted)) {
      const field = find(key);
      if (!field || field.secret) return { ok: false, message: t("view.field.unknown", { name: key }) };
    }
    const done: { key: string; label: string; before: unknown; after: unknown }[] = [];
    for (const [key, value] of Object.entries(wanted)) {
      const field = find(key);
      // poprzednie pole mogło schować to (np. inny rodzaj zmienia zestaw pól)
      if (!field) return { ok: false, message: t("view.field.unknown", { name: key }) };
      const before = field.value;
      const { label } = field;
      await write(key, value);
      done.push({ key, label, before, after: value });
    }
    marked.current = [...new Set([...marked.current, ...done.map((d) => d.label)])];
    markFields(marked.current);
    return {
      ok: true,
      filled: {
        labels: done.map((d) => d.label),
        saves: !!ref.current?.saves,
        undo: async () => {
          for (const d of [...done].reverse()) {
            const now = find(d.key);
            // czego człowiek od tego czasu nie poprawił sam
            if (now && JSON.stringify(now.value) === JSON.stringify(d.after)) await write(d.key, d.before);
          }
          marked.current = marked.current.filter((l) => !done.some((d) => d.label === l));
          markFields(marked.current);
        },
      },
    };
  };

  useAssistantView(form ? { kind: "form", state: describe(form), apply, saved: () => (marked.current = []) } : null);

  // po ponownym narysowaniu pola mogły powstać od nowa
  useEffect(() => {
    if (marked.current.length) markFields(marked.current);
  });
  useEffect(() => () => clearMarks(), []);
}

/** Pole tekstowe (najczęstsze). */
export const textField = (key: string, label: string, value: string, set: (v: string) => void, extra: Partial<AssistantField> = {}): AssistantField => ({ key, label, value, set: (v: never) => set(String(v)), type: "text", ...extra });

export const flagField = (key: string, label: string, value: boolean, set: (v: boolean) => void): AssistantField => ({ key, label, value, set: (v: never) => set(v === true || String(v) === "true"), type: "flag" });

export const choiceField = <V extends string>(key: string, label: string, value: V | null, options: FormOption[], set: (v: V) => void): AssistantField => ({ key, label, value, options, set: (v: never) => set(v as V), type: "choice" });
