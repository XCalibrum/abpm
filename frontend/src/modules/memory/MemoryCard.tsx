// SPDX-License-Identifier: LicenseRef-ABPM
import { Brain, Plus, Search, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, ConfirmDialog, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { useFilterState } from "@/shared/filterState";

export interface MemoryItem {
  id: string;
  run_id: string | null;
  kind: "run" | "note";
  title: string;
  text: string;
  created_at: string;
}
const PAGE = 20;
const formatDate = (iso: string) => new Date(iso).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" });

/**
 * Pamięć agenta i podgląd jego pracy: na czym pracował i jak rozwiązał problem (wpisy po zadaniach), notatki
 * ręczne. Wyszukiwanie, stronicowanie, usuwanie wpisu i wyczyszczenie całej pamięci.
 */
export function MemoryCard({ agentId, remembers }: { agentId: string; remembers: boolean }) {
  const t = useT();
  const [items, setItems] = useState<MemoryItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [next, setNext] = useState<string | null>(null);
  const [query, setQuery] = useFilterState("memory.query", "");
  const [search, setSearch] = useState(() => query.trim());
  const [note, setNote] = useState("");
  const [adding, setAdding] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = `/agents/${agentId}/memory`;

  useEffect(() => {
    const id = setTimeout(() => setSearch(query.trim()), 250);
    return () => clearTimeout(id);
  }, [query]);

  const load = useCallback(
    (cursor?: string) => {
      const params = new URLSearchParams({ limit: String(PAGE) });
      if (cursor) params.set("cursor", cursor);
      if (search) params.set("q", search);
      return api<{ items: MemoryItem[]; total: number; next_cursor: string | null }>(`${base}?${params}`).then(
        (r) => {
          setItems((cur) => (cursor ? [...(cur ?? []), ...r.items] : r.items));
          setTotal(r.total);
          setNext(r.next_cursor);
          setError(null);
        },
        (e: unknown) => setError(humanMessage(e)),
      );
    },
    [base, search],
  );
  useEffect(() => void load(), [load]);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      await load();
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const addNote = () =>
    act(async () => {
      await api(base, { method: "POST", body: { text: note } });
      setNote("");
      setAdding(false);
    });

  return (
    <Card
      title={t("memory.title")}
      collapseKey="agent.memory"
      icon={Brain}
      actions={
        <>
          <Button variant="ghost" aria-label={t("memory.add")} title={t("memory.add")} onClick={() => setAdding(!adding)}>
            {adding ? <X size={14} aria-hidden /> : <Plus size={14} aria-hidden />}
          </Button>
          <Button variant="ghost" aria-label={t("memory.clear")} title={t("memory.clear")} disabled={total === 0} onClick={() => setClearing(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
        </>
      }
    >
      {!remembers && <p className="text-sm text-muted">{t("memory.forgetful")}</p>}
      {error && <p className="text-sm text-danger">{error}</p>}
      {adding && (
        <div className="space-y-2">
          <TextArea label={t("memory.note")} value={note} onChange={setNote} rows={3} />
          <Button variant="primary" disabled={!note.trim()} onClick={() => void addNote()}>
            {t("agent.create")}
          </Button>
        </div>
      )}
      {(total > 0 || search) && (
        <label className="relative block max-w-xs">
          <span className="sr-only">{t("memory.search")}</span>
          <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("memory.search")} className="w-full rounded-md border border-field bg-surface py-1.5 pl-8 pr-2.5 text-sm" />
        </label>
      )}
      {items && items.length === 0 && <p className="text-sm text-muted">{t(search ? "memory.none_found" : "memory.empty")}</p>}
      {items && items.length > 0 && (
        <ul aria-label={t("memory.title")} className="divide-y divide-border">
          {items.map((m) => (
            <li key={m.id} className="py-2">
              <details>
                <summary className="flex cursor-pointer items-center gap-2 text-sm">
                  <span className="min-w-0 flex-1 truncate font-medium">{m.title}</span>
                  <span className="shrink-0 text-xs text-muted">
                    {t(`memory.kind.${m.kind}`)} · {formatDate(m.created_at)}
                  </span>
                </summary>
                <div className="mt-2 space-y-2 pl-1">
                  <Markdown text={m.text} />
                  <Button variant="ghost" onClick={() => void act(() => api(`${base}/${m.id}`, { method: "DELETE" }))}>
                    <Trash2 size={14} aria-hidden />
                    {t("memory.delete")}
                  </Button>
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
      {items && next && <Button onClick={() => void load(next)}>{t("run.more", { count: Math.min(PAGE, total - items.length) })}</Button>}
      <ConfirmDialog
        open={clearing}
        onOpenChange={setClearing}
        title={t("memory.clear_title")}
        message={t("memory.clear_confirm", { count: total })}
        confirmLabel={t("common.delete")}
        onConfirm={() => void act(() => api(base, { method: "DELETE" })).then(() => setClearing(false))}
      />
    </Card>
  );
}
