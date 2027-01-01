// SPDX-License-Identifier: LicenseRef-ABPM
import type { Operation } from "./servicesApi";

export type ParamType = "string" | "number" | "integer" | "boolean" | "array";
export type Location = "path" | "query" | "header" | "bind";

/** Parametr operacji w formularzu: pola zamiast JSON Schema; reszta schematu (`extra`) zostaje nietknięta. */
export interface ParamDraft {
  name: string;
  /** etykieta dla ludzi, nazwa API (`name`) idzie w wywołaniu */
  label: string;
  location: Location;
  required: boolean;
  description: string;
  type: ParamType;
  /** dozwolone wartości po przecinku (dla listy — wartości elementów) */
  options: string;
  min: string;
  max: string;
  def: string;
  style: "repeat" | "csv";
  fixed: string;
  extra: Record<string, unknown>;
  /** ręcznie edytowany schemat JSON (widok zaawansowany) — ma pierwszeństwo przed polami */
  raw: string | null;
}

const HANDLED = ["type", "items", "enum", "minimum", "maximum", "default"];

export const emptyParam = (): ParamDraft => ({ name: "", label: "", location: "query", required: false, description: "", type: "string", options: "", min: "", max: "", def: "", style: "repeat", fixed: "", extra: {}, raw: null });

const text = (v: unknown): string => (v === undefined || v === null ? "" : String(v));

export function paramDraft(param: Operation["params"][number]): ParamDraft {
  const schema = param.schema ?? {};
  const isArray = schema.type === "array";
  const inner = (isArray ? ((schema.items as Record<string, unknown> | undefined) ?? {}) : schema) as Record<string, unknown>;
  const type = (isArray ? "array" : ["number", "integer", "boolean"].includes(String(schema.type)) ? schema.type : "string") as ParamType;
  const extra: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(schema)) if (!HANDLED.includes(k)) extra[k] = v;
  return {
    name: param.name,
    label: param.label ?? "",
    location: param.location,
    required: param.required,
    description: param.description,
    type,
    options: Array.isArray(inner.enum) ? inner.enum.join(", ") : "",
    min: text(schema.minimum),
    max: text(schema.maximum),
    def: text(schema.default),
    style: param.style ?? "repeat",
    fixed: text(param.fixed),
    extra,
    raw: null,
  };
}

const num = (s: string): number | undefined => (s.trim() !== "" && Number.isFinite(Number(s)) ? Number(s) : undefined);

function typed(value: string, type: ParamType): string | number | boolean {
  if (type === "number" || type === "integer") return num(value) ?? value;
  if (type === "boolean") return ["true", "tak"].includes(value.trim().toLowerCase());
  return value;
}

/** JSON Schema parametru ze składanych pól. */
export function paramSchema(d: ParamDraft): Record<string, unknown> {
  if (d.raw !== null) return JSON.parse(d.raw) as Record<string, unknown>;
  const options = d.options.split(",").map((o) => o.trim()).filter(Boolean);
  const itemType: ParamType = d.type === "array" ? "string" : d.type;
  const inner: Record<string, unknown> = { type: itemType };
  if (options.length) inner.enum = options.map((o) => typed(o, itemType));
  if (d.type === "array") {
    return { ...d.extra, type: "array", items: inner, ...(d.def ? { default: d.def } : {}) };
  }
  const out: Record<string, unknown> = { ...d.extra, ...inner };
  if (d.type === "number" || d.type === "integer") {
    if (num(d.min) !== undefined) out.minimum = num(d.min);
    if (num(d.max) !== undefined) out.maximum = num(d.max);
  }
  if (d.def.trim()) out.default = typed(d.def, d.type);
  return out;
}

/** Ciało parametru dla API. */
export function paramBody(d: ParamDraft) {
  const fixed = d.fixed.trim() ? typed(d.fixed, d.type === "array" ? "string" : d.type) : null;
  return {
    name: d.name,
    label: d.label.trim(),
    location: d.location,
    required: fixed !== null ? false : d.required,
    description: d.description,
    schema: paramSchema(d),
    style: d.type === "array" && d.location === "query" ? d.style : "repeat",
    fixed,
  };
}
