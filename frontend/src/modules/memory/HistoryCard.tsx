// SPDX-License-Identifier: LicenseRef-ABPM
import { History, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, Segmented } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { useFilterState } from "@/shared/filterState";

interface AgentRunItem {
  id: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled" | "timeout";
  prompt: string;
  result_text: string | null;
  error: string | null;
  model: string | null;
  cost_usd: number | null;
  num_turns: number | null;
  duration_ms: number | null;
  created_at: string;
}

type Filter = "all" | "succeeded" | "failed";
const PAGE = 20;
const formatDate = (iso: string) => new Date(iso).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" });
const firstLine = (text: string) => text.trim().split("\n")[0]?.slice(0, 140) ?? "";
const seconds = (ms: number | null) => (ms == null ? "—" : `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0)} s`);

/**
 * Historia pracy agenta: kolejne uruchomienia od najnowszych (strona po stronie, „Załaduj więcej”), filtr statusu,
 * podsumowanie i wynik po rozwinięciu. Czas, koszt i model — tylko w widoku zaawansowanym; brak pomiaru to „—”.
 */
export function HistoryCard({ agentId }: { agentId: string }) {
  const t = useT();
  const [items, setItems] = useState<AgentRunItem[] | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [filter, setFilter] = useFilterState<Filter>("history.status", "all");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    (cursor?: string) => {
      const params = new URLSearchParams({ agent_id: agentId, limit: String(PAGE) });
      if (filter !== "all") params.set("status", filter);
      if (cursor) params.set("cursor", cursor);
      return api<{ items: AgentRunItem[]; next_cursor: string | null }>(`/runs?${params}`).then(
        (r) => {
          setItems((cur) => (cursor ? [...(cur ?? []), ...r.items] : r.items));
          setNext(r.next_cursor);
          setError(null);
        },
        (e: unknown) => setError(humanMessage(e)),
      );
    },
    [agentId, filter],
  );
  useEffect(() => {
    setItems(null);
    void load();
  }, [load]);

  const remove = async (id: string) => {
    try {
      await api(`/runs/${id}`, { method: "DELETE" });
      setItems((cur) => cur?.filter((r) => r.id !== id) ?? null);
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  return (
    <Card title={t("history.title")} icon={History} collapseKey="agent.history">
      <Segmented
        label={t("history.filter")}
        value={filter}
        onChange={setFilter}
        options={(["all", "succeeded", "failed"] as Filter[]).map((f) => ({ value: f, label: t(`history.filter.${f}`) }))}
      />
      {error && <p className="text-sm text-danger">{error}</p>}
      {items && items.length === 0 && !error && <p className="text-sm text-muted">{t("history.empty")}</p>}
      {items && items.length > 0 && (
        <ul aria-label={t("history.title")} className="divide-y divide-border">
          {items.map((r) => (
            <li key={r.id} className="py-2">
              <details>
                <summary className="flex cursor-pointer items-center gap-2 text-sm">
                  <span className="min-w-0 flex-1 truncate">{firstLine(r.prompt)}</span>
                  <span className="shrink-0 text-xs text-muted">
                    {t(`history.status.${r.status}`)} · {formatDate(r.created_at)}
                  </span>
                </summary>
                <div className="mt-2 space-y-2 pl-1">
                  {r.result_text ? <Markdown text={r.result_text} /> : r.error ? <p className="text-sm text-danger">{r.error}</p> : null}
                  {r.status !== "queued" && r.status !== "running" && (
                    <Button variant="ghost" onClick={() => void remove(r.id)}>
                      <Trash2 size={14} aria-hidden />
                      {t("history.delete")}
                    </Button>
                  )}
                  <AdvancedOnly>
                    <p className="text-xs text-muted">
                      {t("history.advanced", { time: seconds(r.duration_ms), turns: r.num_turns ?? "—", cost: r.cost_usd == null ? "—" : `$${r.cost_usd.toFixed(4)}`, model: r.model ?? "—" })}
                    </p>
                  </AdvancedOnly>
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
      {next && <Button onClick={() => void load(next)}>{t("history.more")}</Button>}
    </Card>
  );
}
