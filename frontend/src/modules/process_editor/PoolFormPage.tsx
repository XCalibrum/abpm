// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import type { AgentSummary } from "@/modules/agents/agentsApi";
import { Alert, Button, ChoiceField, ConfirmDialog, FormPage, Switch } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { newId, removePool, tidySystemPool, type Pool, type ProcessDetail } from "./processApi";
import { useProcess } from "./useProcess";

function PoolForm({ process, poolId, agents, save, saveErrors }: { process: ProcessDetail; poolId: string; agents: AgentSummary[]; save: ReturnType<typeof useProcess>["save"]; saveErrors: string[] }) {
  const t = useT();
  const navigate = useNavigate();
  const spec = process.spec;
  const base = `/processes/${process.id}`;
  const existing = spec.pools.find((p) => p.id === poolId);
  const steps = spec.steps.filter((s) => s.pool === poolId);
  const taken = new Set(spec.pools.filter((p) => p.id !== poolId && p.agent_id).map((p) => p.agent_id));
  agents = agents.filter((a) => !taken.has(a.id));
  const [agentId, setAgentId] = useState<string | null>(existing?.agent_id ?? null);
  // nazwa poola pochodzi z agenta; istniejący zapis zachowuje wcześniejszą (ręczną) nazwę
  const name = existing?.name ?? "";
  const [error, setError] = useState(!!existing?.error);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [deleting, setDeleting] = useState(false);

  const submit = async () => {
    if (!agentId) {
      setErrors([t("process.pool.pick_agent")]);
      return;
    }
    setErrors([]);
    setBusy(true);
    const pool: Pool = { id: existing?.id ?? newId("p", spec.pools.map((p) => p.id)), agent_id: agentId, name: name.trim(), error };
    const pools = existing ? spec.pools.map((p) => (p.id === pool.id ? pool : p)) : [...spec.pools, pool];
    // pool systemowy zostaje ostatni
    const saved = await save(tidySystemPool({ ...spec, pools }));
    setBusy(false);
    if (saved) navigate(base, { replace: true });
  };
  const remove = async () => {
    if (existing && (await save(removePool(spec, existing.id)))) navigate(base, { replace: true });
    setDeleting(false);
  };

  return (
    <FormPage
      title={existing ? process.pools.find((p) => p.id === poolId)?.name || t("process.pool.agent") : t("process.pool.new")}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: process.name, to: base },
      ]}
      cancelTo={base}
      onSubmit={submit}
      busy={busy}
      errors={[...errors, ...saveErrors]}
      extraActions={
        existing && (
          <Button variant="ghost" aria-label={t("process.pool.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )
      }
    >
      {agents.length === 0 ? (
          <p className="text-sm text-muted">
            {t("empty.agents")}{" "}
            <Link to="/agents/new" className="link">
              {t("agent.new")}
            </Link>
          </p>
        ) : (
          <div className="flex flex-col gap-1">
            <span className="text-sm text-muted">{t("process.pool.selected_agent")}</span>
            <ChoiceField label={t("process.pool.selected_agent")} value={agentId} onChange={setAgentId} choices={agents.map((a) => ({ value: a.id, label: a.name, detail: a.role, title: a.description }))} />
          </div>
      )}
      <div>
        <Switch checked={error} onChange={setError} label={t("process.pool.error")} />
        <p className="pl-11 text-xs text-muted">{t("process.pool.error_hint")}</p>
      </div>
      {existing && (
        <ConfirmDialog
          open={deleting}
          onOpenChange={setDeleting}
          title={t("process.pool.delete_title")}
          message={t("process.pool.delete_confirm", { count: steps.length })}
          confirmLabel={t("common.delete")}
          onConfirm={remove}
        />
      )}
    </FormPage>
  );
}

/** Podwidok poola `/processes/:processId/pools/:poolId` (`new` — nowy tor agenta). */
export function PoolFormPage() {
  const t = useT();
  const { processId = "", poolId = "new" } = useParams();
  const { process, error, saveErrors, save } = useProcess(processId);
  const [agents, setAgents] = useState<AgentSummary[] | null>(null);
  useEffect(() => {
    api<{ items: AgentSummary[] }>("/agents").then((r) => setAgents(r.items), () => setAgents([]));
  }, []);
  if (!process || !agents) return error ? <Alert>{error}</Alert> : null;
  if (process.spec.pools.find((p) => p.id === poolId)?.system) return <Alert>{t("process.pool.system_hint")}</Alert>;
  return <PoolForm process={process} poolId={poolId} agents={agents} save={save} saveErrors={saveErrors} />;
}
