// SPDX-License-Identifier: LicenseRef-ABPM
/** Czego start procesu potrzebuje od człowieka: stałe z bloczka startowego, braki i agent do rozmowy. */
import { initialValues, type Values } from "@/modules/forms";
import type { ProcessDetail } from "@/modules/process_editor/processApi";

const isEventRef = (v: unknown) => v !== null && typeof v === "object" && !Array.isArray(v) && "event" in v;

/** Stałe dane z bloczka startowego (bez odwołań do pól zdarzenia). */
export function startConstants(process: ProcessDetail): Values {
  return Object.fromEntries(Object.entries(process.spec.trigger?.params ?? {}).filter(([, v]) => !isEventRef(v)));
}

export function inputsForm(process: ProcessDetail): ProcessDetail["spec"]["inputs"] {
  const form = process.spec.inputs;
  return form?.sections.some((s) => s.fields.length > 0) ? form : undefined;
}

export function startValues(process: ProcessDetail): Values {
  const form = inputsForm(process);
  return form ? { ...initialValues(form), ...startConstants(process) } : {};
}

/** Czy są wymagane parametry, których nie wypełniają stałe: wtedy trzeba pokazać formularz. */
export function needsValues(process: ProcessDetail): boolean {
  const constants = startConstants(process);
  return (inputsForm(process)?.sections ?? []).some((s) => s.fields.some((f) => f.required && f.type !== "boolean" && !["spacer", "info", "image", "object"].includes(f.type) && constants[f.key] === undefined));
}

/** Agent pierwszego kroku z agentem (idąc od startu), z nim toczy się rozmowa przed uruchomieniem. */
export function chatAgent(process: ProcessDetail): string | null {
  const agents = new Map(process.pools.filter((p) => p.agent_id && !p.missing).map((p) => [p.id, p.agent_id as string]));
  const steps = new Map((process.spec.steps ?? []).map((s) => [s.id, s]));
  const queue = process.spec.start ? [process.spec.start] : [];
  const seen = new Set<string>();
  while (queue.length) {
    const id = queue.shift()!;
    if (seen.has(id)) continue;
    seen.add(id);
    const step = steps.get(id);
    const agent = step && agents.get(step.pool);
    if (agent) return agent;
    queue.push(...(process.spec.edges ?? []).filter((e) => e.source === id).map((e) => e.target));
  }
  return null;
}

/** Proces z zadaniami dla człowieka otwiera się od razu w Moich zadaniach. */
export function runPath(process: ProcessDetail | null, runId: string): string {
  const human = process?.spec.steps?.some((s) => s.kind === "manual" || s.kind === "review");
  return human ? `/tasks?run=${runId}` : `/runs/${runId}`;
}
