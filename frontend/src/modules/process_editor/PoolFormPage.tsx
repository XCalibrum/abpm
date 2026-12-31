// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { agentSource } from "@/modules/agents/agentsApi";
import { Alert, Button, ConfirmDialog, FormPage, PickerChoiceField, Switch } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { useT } from "@/shared/i18n";
import { newId, removePool, tidySystemPool, type Pool, type ProcessDetail } from "./processApi";
import { PresenceMark, SyncNotice, useTouched } from "@/modules/presence";
import { useProcess } from "./useProcess";

function PoolForm({ process, poolId, save, saveErrors, notice, touch }: { process: ProcessDetail; poolId: string; save: ReturnType<typeof useProcess>["save"]; saveErrors: string[]; notice: ReactNode; touch: ReturnType<typeof useTouched>["props"] }) {
  const t = useT();
  const navigate = useNavigate();
  const access = useAccess();
  const spec = process.spec;
  const base = `/processes/${process.id}`;
  const existing = spec.pools.find((p) => p.id === poolId);
  const steps = spec.steps.filter((s) => s.pool === poolId);
  // agent może mieć jeden tor, więc zajętych w innych torach nie ma na liście
  const taken = spec.pools.filter((p) => p.id !== poolId && p.agent_id).map((p) => p.agent_id!);
  const takenKey = taken.join(",");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const agents = useMemo(() => agentSource(taken), [takenKey]);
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
      return false;
    }
    setErrors([]);
    setBusy(true);
    const saved = await save((fresh) => {
      const pool: Pool = { id: existing?.id ?? newId("p", fresh.pools.map((p) => p.id)), agent_id: agentId, name: name.trim(), error };
      if (existing && !fresh.pools.some((p) => p.id === existing.id)) return null;
      const pools = existing ? fresh.pools.map((p) => (p.id === pool.id ? pool : p)) : [...fresh.pools, pool];
      // pool systemowy zostaje ostatni
      return tidySystemPool({ ...fresh, pools });
    });
    setBusy(false);
    if (saved && !existing) navigate(base, { replace: true });
    return !!saved;
  };
  const remove = async () => {
    if (existing && (await save((fresh) => removePool(fresh, existing.id)))) navigate(base, { replace: true });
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
      autoSave={existing ? [agentId, error] : undefined}
      submitLabel={existing ? undefined : t("agent.create")}
      busy={busy}
      errors={[...errors, ...saveErrors]}
      extraActions={
        <>
        <PresenceMark kind="process" id={process.id} />
        {existing && (
          <Button variant="ghost" aria-label={t("process.pool.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )}
        </>
      }
    >
      {notice}
      <div className="space-y-4" {...touch}>
        <div className="flex flex-col gap-1">
          <span className="text-sm text-muted">{t("process.pool.selected_agent")}</span>
          <PickerChoiceField
            labelHidden
            label={t("process.pool.selected_agent")}
            source={agents}
            value={agentId}
            currentLabel={process.pools.find((p) => p.id === poolId)?.agent_name ?? undefined}
            onChange={setAgentId}
            empty={
              <p className="text-sm text-muted">
                {t("empty.agents")}{" "}
                <Link to="/agents/new" className="link">
                  {t("agent.new")}
                </Link>
              </p>
            }
          />
          {agentId && access.allows("agent.manage") && (
            <Link to={`/agents/${agentId}`} className="link self-start text-sm">
              {t("process.pool.agent_details")}
            </Link>
          )}
        </div>
      <div>
        <Switch checked={error} onChange={setError} label={t("process.pool.error")} />
        <p className="pl-11 text-xs text-muted">{t("process.pool.error_hint")}</p>
      </div>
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
  const touched = useTouched();
  const navigate = useNavigate();
  const { process, error, saveErrors, save, conflict, stale, epoch, load, overwrite } = useProcess(processId, { dirty: touched.dirty });
  if (!process) return error ? <Alert>{error}</Alert> : null;
  if (process.spec.pools.find((p) => p.id === poolId)?.system) return <Alert>{t("process.pool.system_hint")}</Alert>;
  return (
    <PoolForm
      key={epoch}
      process={process}
      poolId={poolId}
      save={save}
      saveErrors={saveErrors}
      touch={touched.props}
      notice={
        <SyncNotice
          conflict={conflict}
          stale={stale}
          onLoad={() => {
            touched.reset();
            void load();
          }}
          onOverwrite={() => void overwrite().then((saved) => saved && navigate(`/processes/${process.id}`, { replace: true }))}
        />
      }
    />
  );
}
