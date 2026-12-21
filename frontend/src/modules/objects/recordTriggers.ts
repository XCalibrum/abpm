// SPDX-License-Identifier: LicenseRef-ABPM
/** Wyzwalacze rekordów: typy z API `/objects/{id}/record-triggers`. */
import type { FilterGroup } from "@/modules/design_system";
import type { QuickParam } from "./quickActions";

export type TriggerEvent = "create" | "update" | "both";
export type TriggerRunStatus = "started" | "failed" | "loop";

export interface TriggerRun {
  id: string;
  record_id: string;
  event: "create" | "update";
  status: TriggerRunStatus;
  run_id: string | null;
  error: string;
  depth: number;
  created_at: string;
}

export interface RecordTrigger {
  id: string;
  label: string;
  description: string;
  enabled: boolean;
  event: TriggerEvent;
  process_id: string;
  process_name: string;
  params: QuickParam[];
  condition: FilterGroup;
  fields: string[];
  /** uwagi, przez które włączony wyzwalacz nie zapisze się, a wyłączony nie da się włączyć */
  problems: string[];
  last_run: TriggerRun | null;
}

/** Pełna definicja do zapisu (PUT przyjmuje spec w całości). */
export const triggerBody = (r: RecordTrigger) => ({ label: r.label, description: r.description, enabled: r.enabled, event: r.event, process_id: r.process_id, params: r.params, condition: r.condition, fields: r.fields });
