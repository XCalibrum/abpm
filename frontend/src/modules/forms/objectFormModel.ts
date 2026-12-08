// SPDX-License-Identifier: LicenseRef-ABPM
/** Pola obiektu jako formularz do wypełnienia (jak `to_form` na serwerze): nowy rekord przy starcie procesu. */
import { useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import type { FieldType, Form, FormField, FormSection } from "./formModel";

export interface ObjectColumn {
  key: string;
  label: string;
  type: string;
  required?: boolean;
  hidden?: boolean;
  section?: string;
  options?: FormField["options"];
  ref_object?: string;
}

/** Pola opublikowanej definicji, które da się podać przy starcie (bez ukrytych i plików). */
function useDefinition(objectId: string): { columns: ObjectColumn[] | null; error: string | null } {
  const [state, setState] = useState<{ id: string; columns: ObjectColumn[] | null; error: string | null }>({ id: "", columns: null, error: null });
  useEffect(() => {
    if (!objectId) return;
    let stop = false;
    api<{ fields: ObjectColumn[] }>(`/objects/${objectId}?live=true`).then(
      (r) => !stop && setState({ id: objectId, columns: r.fields.filter((f) => !f.hidden && f.type !== "file"), error: null }),
      (e: unknown) => !stop && setState({ id: objectId, columns: null, error: humanMessage(e) }),
    );
    return () => void (stop = true);
  }, [objectId]);
  return objectId && state.id === objectId ? state : { columns: null, error: null };
}

export function useObjectFields(objectId: string): ObjectColumn[] {
  return useDefinition(objectId).columns ?? [];
}

export function useObjectForm(objectId: string): { form: Form | null; error: string | null } {
  const { columns, error } = useDefinition(objectId);
  if (!columns) return { form: null, error };
  const sections = new Map<string, FormSection>();
  for (const c of columns) {
    const title = c.section ?? "";
    const section = sections.get(title) ?? { title, columns: 1, fields: [] };
    sections.set(title, section);
    const reference = c.type === "reference";
    section.fields.push({
      key: c.key,
      label: c.label,
      type: (reference ? "record" : c.type) as FieldType,
      required: !!c.required,
      help: "",
      options: c.options ?? [],
      ...(reference ? { object_id: c.ref_object, existing_only: true } : {}),
    });
  }
  return { form: { sections: [...sections.values()] }, error };
}
