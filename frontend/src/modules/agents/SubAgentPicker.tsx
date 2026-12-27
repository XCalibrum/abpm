// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button, FullScreenView, InputField, Pagination, ToggleList, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { AgentAvatar } from "./AgentAvatar";
import type { AgentSummary } from "./agentsApi";

/**
 * Wybór sub-agentów: przycisk „Dodaj” otwiera podwidok z breadcrumbem, szukaniem po nazwie, roli i modelu,
 * zaznaczaniem i widocznym limitem. Wybrani agenci widać na liście karty. Agent nie wybiera sam siebie.
 */
export function SubAgentPicker({ selfId, crumbs, value, max, onChange }: { selfId: string; crumbs: string[]; value: string[]; max: number; onChange: (ids: string[]) => void }) {
  const t = useT();
  const [data, setData] = useState<{ items: AgentSummary[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [needle, setNeedle] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  /** czy jest w ogóle kogo wybrać (z pustym szukaniem) */
  const [any, setAny] = useState(true);
  useEffect(() => {
    const timer = setTimeout(() => (setNeedle(q.trim()), setPage(1)), 250);
    return () => clearTimeout(timer);
  }, [q]);
  useEffect(() => {
    let alive = true;
    const query = new URLSearchParams({ exclude: selfId, limit: String(size), offset: String((page - 1) * size) });
    if (needle) query.set("text", needle);
    api<{ items: AgentSummary[]; total?: number }>(`/agents?${query}`).then(
      (r) => {
        if (!alive) return;
        const total = r.total ?? r.items.length;
        setData({ items: r.items, total });
        if (!needle) setAny(total > 0);
      },
      (e: unknown) => alive && setError(humanMessage(e)),
    );
    return () => {
      alive = false;
    };
  }, [selfId, needle, page, size]);
  const chosen = useMemo(() => new Set(value), [value]);
  const shown = data?.items ?? [];
  const names = useLocalizedMany(shown.map((x) => `agent:${x.id}:name`));
  const nameOf = (x: AgentSummary) => names[`agent:${x.id}:name`] ?? x.name;
  const toggle = (id: string, on: boolean) => {
    if (on && value.length >= max) return;
    onChange(on ? [...value.filter((x) => x !== id), id] : value.filter((x) => x !== id));
  };
  if (error) return <p className="text-sm text-danger">{error}</p>;
  if (!data) return <p className="text-sm text-muted">{t("common.loading")}</p>;
  if (!any) return <p className="text-sm text-muted">{t("agent.sub_agents.empty")}</p>;
  const items = shown.map((a) => ({
    key: a.id,
    label: [nameOf(a), a.role, a.model].filter(Boolean).join(" · "),
    checked: chosen.has(a.id),
    disabled: !chosen.has(a.id) && value.length >= max,
    badge: <AgentAvatar id={a.id} name={a.name} color={a.avatar.color} size={20} />,
  }));
  const counter = <span className="text-xs text-muted">{t("agent.sub_agents.count", { n: value.length, max })}</span>;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      {counter}
      <Button onClick={() => setOpen(true)}>
        <Plus size={14} aria-hidden />
        {t("picker.add")}
      </Button>
      <FullScreenView open={open} onOpenChange={setOpen} crumbs={[...crumbs, t("agent.sub_agents.pick")]} actions={counter}>
        <div className="mx-auto max-w-3xl space-y-3">
          <div className="relative">
            <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-[2.15rem] text-muted" />
            <InputField label={t("agent.sub_agents.search")} value={q} onChange={setQ} placeholder={t("agent.sub_agents.search_hint")} className="[&_input]:pl-8" />
          </div>
          {items.length === 0 ? <p className="text-sm text-muted">{t("agent.sub_agents.nothing")}</p> : <ToggleList label={t("agent.sub_agents.pick")} items={items} onToggle={toggle} />}
          <Pagination kind="rows" page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
        </div>
      </FullScreenView>
    </div>
  );
}
