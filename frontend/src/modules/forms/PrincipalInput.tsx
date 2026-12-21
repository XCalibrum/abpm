// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useState } from "react";
import { GROUP_SOURCE, PERSON_SOURCE, PickerChoiceField, usePage, type PickerSource } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { FormField } from "./formModel";

type Row = { id: string };

/** Nazwa wskazanej osoby albo grupy (wartość to identyfikator), dociągana po `ids`. */
function useLabel(source: PickerSource<Row>, id: string) {
  const [label, setLabel] = useState<string | undefined>(undefined);
  const remember = useCallback(
    (rows: Row[]) => {
      const hit = rows.map((r) => source.toItem(r)).find((i) => i.id === id);
      if (hit) setLabel(hit.label);
    },
    [source, id],
  );
  usePage(source, { ids: id, limit: 1 }, !id, remember);
  return label;
}

/** Parametr „Użytkownik” albo „Grupa użytkowników”: wybór w oknie z szukaniem i stronami, wartość to identyfikator. */
export function PrincipalInput({ field, value, onChange, error }: { field: FormField; value: unknown; onChange: (v: unknown) => void; error?: string }) {
  const t = useT();
  const source = (field.type === "group" ? GROUP_SOURCE : PERSON_SOURCE) as unknown as PickerSource<Row>;
  const id = typeof value === "string" ? value : "";
  const current = useLabel(source, id);
  const label = field.required ? `${field.label} *` : field.label;
  return (
    <div aria-invalid={error ? true : undefined}>
      <PickerChoiceField
        label={label}
        source={source}
        value={id || null}
        onChange={onChange}
        currentLabel={current}
        modalOnly
        empty={<p className="text-sm text-muted">{t(field.type === "group" ? "empty.groups" : "empty.people")}</p>}
      />
      {field.help && <p className="text-xs text-muted">{field.help}</p>}
      {error && <p className="mt-1 text-xs text-danger">{error}</p>}
    </div>
  );
}
