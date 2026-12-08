// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { Modal } from "@/modules/design_system";
import { PathTree } from "@/modules/forms";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

const cache = new Map<string, Promise<unknown>>();

/** Przykład zdarzenia (z usługi wyzwalającej, która je publikuje), pobierany raz na nazwę zdarzenia. */
export function useEventSample(event: string): { sample: unknown; loaded: boolean } {
  const [state, setState] = useState<{ sample: unknown; loaded: boolean }>({ sample: null, loaded: false });
  useEffect(() => {
    if (!event) {
      setState({ sample: null, loaded: true });
      return;
    }
    let live = true;
    if (!cache.has(event)) {
      cache.set(event, api<{ payload: unknown }>(`/trigger-services/event-sample?event=${encodeURIComponent(event)}`).then((r) => r.payload, () => null));
    }
    void cache.get(event)?.then((p) => live && setState({ sample: p, loaded: true }));
    return () => {
      live = false;
    };
  }, [event]);
  return state;
}

/** Pierwszy wiersz listy pod ścieżką `a.b` przykładu zdarzenia (brak = `null`). */
export function firstRow(sample: unknown, path: string): unknown {
  let cur: unknown = sample;
  for (const part of path.split(".").filter(Boolean)) {
    if (Array.isArray(cur)) cur = cur[Number(part)];
    else if (cur !== null && typeof cur === "object") cur = (cur as Record<string, unknown>)[part];
    else return null;
  }
  return Array.isArray(cur) ? (cur[0] ?? null) : null;
}

/** Lista obiektów (wiersze tabeli): nie pusta i bez skalarnych ani zagnieżdżonych list. */
const rowList = (v: unknown): boolean => Array.isArray(v) && v.length > 0 && v.every((x) => x !== null && typeof x === "object" && !Array.isArray(x));

/**
 * Wybór pola zdarzenia dla parametru startu: drzewo przykładu zdarzenia (jak w wyborze źródła) z wyszukiwarką,
 * rozwijaniem i podglądem wartości. Kliknięcie pola wstawia jego ścieżkę do parametru i zamyka okno.
 */
export function EventFieldPicker({ open, onClose, label, value, event, table, rowOf, onPick }: { open: boolean; onClose: () => void; label: string; value: string; event: string; table: boolean; rowOf?: string; onPick: (path: string) => void }) {
  const t = useT();
  const { sample: whole, loaded } = useEventSample(event);
  // wybór kolumny: drzewo pierwszego wiersza listy, ścieżka jest liczona od wiersza
  const sample = rowOf === undefined ? whole : firstRow(whole, rowOf);
  const allow = table && rowOf === undefined ? rowList : undefined;
  return (
    <Modal open={open} onOpenChange={(o) => !o && onClose()} title={t("process.trigger.pick_event_field")} kicker={label}>
      <p className="mb-3 text-sm text-muted">{t(rowOf !== undefined ? "process.trigger.column_hint" : table ? "process.trigger.event_field_table_hint" : "process.trigger.event_field_hint")}</p>
      {!loaded ? (
        <p className="text-sm text-muted">{t("common.loading")}</p>
      ) : sample === null || sample === undefined ? (
        <p className="text-sm text-muted">{t(table ? "process.trigger.no_list_fields" : "process.trigger.no_sample")}</p>
      ) : (
        <PathTree sample={sample} picked={value} label={t("process.trigger.event_fields")} allow={allow} fill onPick={(p) => { onPick(p); onClose(); }} />
      )}
    </Modal>
  );
}