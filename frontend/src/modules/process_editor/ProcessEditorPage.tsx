// SPDX-License-Identifier: LicenseRef-ABPM
import { AppWindow, Cpu, Gauge, History, Pencil, Play, Plus, Rocket, Trash2, Undo2, Workflow } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, ConfirmDialog, EmptyState, ExportLink, LinkButton, Page } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { channelKinds, KEYS, useSettings } from "@/modules/settings/api";
import { PresenceMark, SyncNotice } from "@/modules/presence";
import { api, humanMessage } from "@/shared/api";
import { AdvancedOnly } from "@/modules/shell";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { ProcessCanvas } from "./ProcessCanvas";
import type { ProcessDetail, ProcessSpec } from "./processApi";
import { changedSteps, ProcessAssistant } from "./ProcessAssistant";
import { useProcess } from "./useProcess";

/** Edytor procesu `/processes/:processId`: kanwa z bloczkiem startowym, poolami i krokami; każda zmiana zapisuje się od razu. */
export function ProcessEditorPage() {
  const t = useT();
  const { processId = "" } = useParams();
  const navigate = useNavigate();
  const access = useAccess();
  const { process, error, saveErrors, save, replace, settle, refresh, conflict, stale, load, overwrite } = useProcess(processId);
  const [deleting, setDeleting] = useState(false);
  const [discarding, setDiscarding] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  // czat z agentem: szkic sprzed jego zmian (wyróżnienie i cofnięcie) oraz blokada edycji, gdy agent pracuje
  const [before, setBefore] = useState<ProcessSpec | null>(null);
  const [working, setWorking] = useState(false);
  const [chatting, setChatting] = useState(false);
  const [agentSlot, setAgentSlot] = useState<HTMLSpanElement | null>(null);
  const current = process?.spec;
  const changed = useMemo(() => (before && current ? changedSteps(before, current) : undefined), [before, current]);
  const edit = (next: ProcessSpec) => {
    setBefore(null);
    return save(next);
  };
  const { items: settings } = useSettings();
  const kinds = channelKinds(settings);
  const base = `/processes/${processId}`;

  const remove = async () => {
    try {
      await api(base, { method: "DELETE" });
      navigate("/processes", { replace: true });
    } catch (e) {
      setActionError(humanMessage(e));
      setDeleting(false);
    }
  };

  const discard = async () => {
    try {
      replace(await api<ProcessDetail>(`${base}/discard-draft`, { method: "POST" }));
      setDiscarding(false);
    } catch (e) {
      setActionError(humanMessage(e));
      setDiscarding(false);
    }
  };

  const shownName = useLocalized(process ? `process:${process.id}:name` : null, process?.name ?? "");
  if (!process) return error ? <Alert>{error}</Alert> : null;
  const s = process.spec;
  const published = process.published_version !== null;

  return (
    <Page
      className="max-w-none"
      comments={{ kind: "process", id: process.id }}
      title={shownName}
      crumbs={[{ label: t("nav.processes"), to: "/processes" }]}
      actions={
        <div className="flex flex-wrap items-center justify-end gap-2">
        <span ref={setAgentSlot} className="contents" />
        <div className="flex flex-wrap items-center justify-end gap-2 aria-disabled:opacity-50" aria-disabled={working || undefined} {...(working ? { inert: "" } : {})}>
          <PresenceMark kind="process" id={process.id} />
          <LinkButton to={`${base}/properties`} variant="ghost" aria-label={t("process.edit")} title={t("process.edit")}>
            <Pencil size={14} aria-hidden />
          </LinkButton>
          {(kinds.desktop || kinds.mail || kinds.salesforce) && (
            <LinkButton to={`${base}/channels`} variant="ghost" aria-label={t("process.channels")} title={t("process.channels")}>
              <AppWindow size={14} aria-hidden />
            </LinkButton>
          )}
          <ExportLink kind="process" id={process.id} name={process.name} />
          <Button variant="ghost" aria-label={t("process.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
          <LinkButton to={`${base}/history`} variant="ghost" aria-label={t("process.history")} title={t("process.history")}>
            <History size={14} aria-hidden />
          </LinkButton>
          {published && (
            <AdvancedOnly inline>
              <LinkButton to={`${base}/autonomy`} variant="ghost" aria-label={t("autonomy.title")} title={t("autonomy.title")}>
                <Gauge size={14} className="text-advanced" aria-hidden />
              </LinkButton>
              {settings[KEYS.compilerEnabled]?.value === true && (
                <LinkButton to={`${base}/compiler`} variant="ghost" aria-label={t("compiler.title")} title={t("compiler.title")}>
                  <Cpu size={14} className="text-advanced" aria-hidden />
                </LinkButton>
              )}
            </AdvancedOnly>
          )}
          {published && process.has_unpublished_changes && (
            <Button variant="ghost" aria-label={t("process.discard")} title={t("process.discard")} onClick={() => setDiscarding(true)}>
              <Undo2 size={14} aria-hidden />
            </Button>
          )}
          {(!published || process.has_unpublished_changes) && (
            <LinkButton to={`${base}/publish`}>
              <Rocket size={14} aria-hidden />
              {t("process.publish")}
            </LinkButton>
          )}
          {published && process.spec.trigger?.kind !== "event" && (
            <LinkButton to={`/runs/new?process=${process.id}`}>
              <Play size={14} aria-hidden />
              {t("run.start_submit")}
            </LinkButton>
          )}
          <LinkButton to={`${base}/pools/new`} variant="primary">
            <Plus size={14} aria-hidden />
            {t("process.pool.new")}
          </LinkButton>
        </div>
        </div>
      }
    >
      <p className="text-sm text-muted" data-testid="process-state">
        {published ? (process.has_unpublished_changes ? t("process.state.draft", { version: process.published_version ?? 0 }) : t("process.state.clean", { version: process.published_version ?? 0 })) : t("process.state.unpublished")}
      </p>
      {actionError && <Alert>{actionError}</Alert>}
      {saveErrors.length > 0 && <Alert>{saveErrors.join(" ")}</Alert>}
      <SyncNotice conflict={conflict} stale={stale} onLoad={() => { setBefore(null); void load(); }} onOverwrite={() => void overwrite()} />
      {process.pools.length === 0 ? (
        <EmptyState
          icon={Workflow}
          text={t("empty.pools")}
          action={
            <div className="flex flex-wrap items-center justify-center gap-2">
              <LinkButton to={`${base}/pools/new`} variant="primary">
                {t("process.pool.pick")}
              </LinkButton>
              <Button variant="secondary" disabled={working} onClick={() => void edit({ ...s, pools: [{ id: "system", name: "", agent_id: null, system: true }] })}>
                {t("process.pool.no_agent")}
              </Button>
            </div>
          }
        />
      ) : (
        <ProcessCanvas processId={process.id} spec={s} pools={process.pools} issues={process.issues} onChange={(next) => void edit(next)} readOnly={working} busy={working} changed={changed} follow={chatting} onOpenStep={(id) => !working && navigate(`${base}/steps/${id}`)} onOpenPool={(id) => !working && navigate(`${base}/pools/${id}`)} onOpenAgent={access.allows("agent.manage") ? (id) => navigate(`/agents/${id}`) : undefined} onOpenStart={() => !working && navigate(`${base}/start`)} onOpenCheckpoint={(id) => !working && navigate(`${base}/checkpoints/${id}`)} />
      )}
      <ProcessAssistant
        slot={agentSlot}
        process={process}
        changed={(changed?.size ?? 0) > 0 || (!!before && JSON.stringify(before) !== JSON.stringify(s))}
        beforeSend={async () => {
          await settle();
          setBefore((await refresh())?.spec ?? null);
        }}
        onActivity={() => void refresh()}
        onWorking={setWorking}
        onOpen={setChatting}
        onUndo={() => before && void edit(before)}
      />
      <ConfirmDialog open={discarding} onOpenChange={setDiscarding} title={t("process.discard_title")} message={t("process.discard_confirm")} confirmLabel={t("process.discard")} onConfirm={discard} />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("process.delete_title")} message={t("process.delete_confirm", { name: process.name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Page>
  );
}
