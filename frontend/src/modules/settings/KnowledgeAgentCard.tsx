// SPDX-License-Identifier: LicenseRef-ABPM
import { Network } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ModelField, Pagination, ProgressIndicator, Segmented, Switch, TextField, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { KEYS } from "./api";
import type { PaneProps } from "./RuntimeTabs";

const RUNTIMES = ["claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"] as const;

interface Job {
  id: string;
  unit_kind: "process" | "conversation" | "run";
  run_id: string | null;
  owner: string;
  status: "running" | "succeeded" | "failed";
  added: number;
  error: string | null;
  updated_at: string;
}

/** Historia zadań agenta: bez treści, bo administrator nie ma dostępu do cudzych rozmów. */
function Jobs() {
  const t = useT();
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<{ items: Job[]; total: number } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    api<{ items: Job[]; total: number }>(`/knowledge-agent/jobs?limit=${size}&offset=${(page - 1) * size}`).then(
      (next) => live && (setData(next), setError("")),
      (e: unknown) => live && setError(humanMessage(e)),
    );
    return () => {
      live = false;
    };
  }, [page, size]);

  if (error) return <Alert>{error}</Alert>;
  if (!data) return <ProgressIndicator active />;
  if (data.total === 0) return <p className="text-sm text-muted">{t("settings.knowledge_agent.empty")}</p>;
  return (
    <div className="space-y-2">
      <ul aria-label={t("settings.knowledge_agent.history")} className="divide-y divide-border">
        {data.items.map((job) => {
          const name = t(`settings.knowledge_agent.unit.${job.unit_kind}`);
          return (
            <li key={job.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5 text-sm">
              <span className="min-w-0 break-words">
                {job.run_id ? (
                  <Link to={`/runs/${job.run_id}`} className="link">
                    {name}
                  </Link>
                ) : (
                  name
                )}
                <span className="ml-2 text-xs text-muted">{[job.owner, new Date(job.updated_at).toLocaleString()].filter(Boolean).join(" · ")}</span>
                {job.error && <span className="block text-xs text-danger">{job.error}</span>}
              </span>
              <span className="shrink-0 text-xs text-muted">
                {job.status === "succeeded" ? t("settings.knowledge_agent.added", { count: job.added }) : t(`settings.knowledge_agent.status.${job.status}`)}
              </span>
            </li>
          );
        })}
      </ul>
      <Pagination kind="rows" page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} label={t("settings.knowledge_agent.pages")} />
    </div>
  );
}

/** Agent w tle dopisujący powiązania wiedzy: włącznik, model, limity i historia. */
export function KnowledgeAgentCard({ items, errors, save, history }: PaneProps & { history: boolean }) {
  const t = useT();
  const enabled = items[KEYS.relationsEnabled]?.value === true;
  const runtime = String(items[KEYS.relationsRuntime]?.value ?? "");
  const model = String(items[KEYS.relationsModel]?.value ?? "");
  const error = (key: string) => errors[key] && <p className="text-xs text-danger">{errors[key]}</p>;
  const number = (key: string, label: string) => (
    <TextField type="number" label={label} value={String(items[key]?.value ?? "")} onCommit={(v) => void save(key, Number.parseInt(v, 10))} error={errors[key]} />
  );
  // zmiana wykonawcy czyści model: nazwa modelu jednego wykonawcy nie pasuje do innego
  const pickRuntime = async (value: string) => {
    if (await save(KEYS.relationsRuntime, value)) void save(KEYS.relationsModel, "");
  };
  return (
    <Card title={t("settings.knowledge_agent")} icon={Network} collapseKey="settings-knowledge-agent" info={t("settings.knowledge_agent.info")}>
      <Switch checked={enabled} onChange={(v) => void save(KEYS.relationsEnabled, v)} label={t("settings.knowledge_agent.enabled")} />
      {error(KEYS.relationsEnabled)}
      {enabled && (
        <>
          <Segmented
            label={t("settings.knowledge_agent.runtime")}
            tone="accent"
            value={runtime}
            onChange={(v) => void pickRuntime(v)}
            options={[{ value: "", label: t("settings.knowledge_agent.runtime.assist") }, ...RUNTIMES.map((r) => ({ value: r as string, label: t(`agent.runtime.${r}`) }))]}
          />
          {error(KEYS.relationsRuntime)}
          {runtime && <ModelField label={t("settings.knowledge_agent.model")} runtime={runtime} value={model || null} defaultLabel={t("settings.ai.runtime_default")} onChange={(m) => void save(KEYS.relationsModel, m ?? "")} error={errors[KEYS.relationsModel]} />}
          <div className="grid gap-3 sm:grid-cols-2">
            {number(KEYS.relationsPerRound, t("settings.knowledge_agent.per_round"))}
            {number(KEYS.relationsDaily, t("settings.knowledge_agent.daily"))}
          </div>
        </>
      )}
      {history && <Jobs />}
    </Card>
  );
}
