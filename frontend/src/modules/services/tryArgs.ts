// SPDX-License-Identifier: LicenseRef-ABPM
/** Pola formularza próbnego wywołania operacji, wyprowadzone z JSON Schema argumentów. */

type Schema = Record<string, unknown>;

export type TryKind = "text" | "number" | "integer" | "boolean" | "enum" | "json";

export interface TryField {
  /** klucz w argumentach, dla pól treści `body.<nazwa>` */
  key: string;
  name: string;
  kind: TryKind;
  required: boolean;
  description: string;
  options: string[];
  /** pole należy do treści zapytania (`body`) */
  inBody: boolean;
}

const asSchema = (v: unknown): Schema => (v && typeof v === "object" && !Array.isArray(v) ? (v as Schema) : {});

function kindOf(s: Schema): TryKind {
  if (Array.isArray(s.enum) && s.enum.length > 0) return "enum";
  const type = Array.isArray(s.type) ? s.type.find((x) => x !== "null") : s.type;
  if (type === "boolean") return "boolean";
  if (type === "number") return "number";
  if (type === "integer") return "integer";
  if (type === "object" || type === "array") return "json";
  return "text";
}

function fieldsOf(schema: Schema, prefix: string, inBody: boolean): TryField[] {
  const props = asSchema(schema.properties);
  const required = Array.isArray(schema.required) ? (schema.required as string[]) : [];
  return Object.entries(props).map(([name, raw]) => {
    const s = asSchema(raw);
    return {
      key: prefix + name,
      name,
      kind: kindOf(s),
      required: required.includes(name),
      description: typeof s.description === "string" ? s.description : "",
      options: Array.isArray(s.enum) ? s.enum.map(String) : [],
      inBody,
    };
  });
}

/** Parametry ścieżki, zapytania i nagłówków, a treść obiektowa rozbita na osobne pola. */
export function tryFields(input: unknown): TryField[] {
  const schema = asSchema(input);
  const out: TryField[] = [];
  for (const f of fieldsOf(schema, "", false)) {
    const body = asSchema(asSchema(schema.properties)[f.name]);
    if (f.name === "body" && f.kind === "json" && Object.keys(asSchema(body.properties)).length > 0) {
      out.push(...fieldsOf(body, "body.", true));
    } else {
      out.push(f);
    }
  }
  return out;
}

function parseValue(f: TryField, text: string): unknown {
  if (f.kind === "boolean") return text === "true";
  if (f.kind === "number" || f.kind === "integer") {
    const n = Number(text.replace(",", "."));
    if (Number.isNaN(n)) throw new Error(f.name);
    return n;
  }
  if (f.kind === "json") return JSON.parse(text);
  return text;
}

/** Argumenty wywołania z wartości pól. Puste pola pomija, błędny zapis rzuca błąd z nazwą pola. */
export function buildArgs(fields: TryField[], values: Record<string, string>): Record<string, unknown> {
  const args: Record<string, unknown> = {};
  const body: Record<string, unknown> = {};
  for (const f of fields) {
    const text = values[f.key] ?? "";
    if (f.kind !== "boolean" && !text.trim()) continue;
    if (f.kind === "boolean" && text === "") continue;
    let value: unknown;
    try {
      value = parseValue(f, text);
    } catch {
      throw new Error(f.name);
    }
    if (f.inBody) body[f.name] = value;
    else args[f.name] = value;
  }
  if (Object.keys(body).length > 0) args.body = body;
  return args;
}

/** Wartości pól z argumentów (przy przejściu z JSON do formularza). */
export function valuesFromArgs(fields: TryField[], args: Record<string, unknown>): Record<string, string> {
  const values: Record<string, string> = {};
  const body = asSchema(args.body);
  for (const f of fields) {
    const v = f.inBody ? body[f.name] : args[f.name];
    if (v === undefined || v === null) continue;
    values[f.key] = f.kind === "json" ? JSON.stringify(v, null, 2) : String(v);
  }
  return values;
}
