// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { Trash2, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { agentSource } from "@/modules/agents/agentsApi";
import { Alert, Button, Card, FormPage, ModelField, PickerChoiceField, Switch, TextArea, TextField } from "@/modules/design_system";
import { PresenceMark, SyncNotice, useTouched } from "@/modules/presence";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { AssigneesField } from "./AssigneesField";
import type { Checkpoint, ProcessDetail } from "./processApi";
import { useProcess } from "./useProcess";

/** Nazwa i środowisko wybranego agenta (od środowiska zależy lista modeli). */
function useAgent(id: string | null) {
  const [agent, setAgent] = useState<{ id: string; name: string; runtime: string } | null>(null);
  useEffect(() => {
    if (!id) return;
    let live = true;
    api<{ name: string; spec: { runtime: string } }>(`/agents/${encodeURIComponent(id)}`)
      .then((a) => live && setAgent({ id, name: a.name, runtime: a.spec.runtime }))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [id]);
  return agent && agent.id === id ? agent : null;
}

function CheckpointForm({ process, point, save, saveErrors, notice, touch }: { process: ProcessDetail; point: Checkpoint; save: ReturnType<typeof useProcess>["save"]; saveErrors: string[]; notice: ReactNode; touch: ReturnType<typeof useTouched>["props"] }) {
  const t = useT();
  const navigate = useNavigate();
  const base = `/processes/${process.id}`;
  const [draft, setDraft] = useState(point);
  const [busy, setBusy] = useState(false);
  // pole tekstowe zapisuje się przy opuszczeniu, także tuż przed wysłaniem formularza: stąd referencja
  const latest = useRef(point);
  const set = (patch: Partial<Checkpoint>) => {
    latest.current = { ...latest.current, ...patch };
    setDraft(latest.current);
  };
  const agents = useMemo(() => agentSource(), []);
  const lane = process.spec.pools.find((p) => !p.system && p.agent_id);
  const agent = useAgent(draft.agent_id ?? lane?.agent_id ?? null);

  useAssistantForm({ saves: true, fields: [textField("title", t("checkpoint.title"), draft.title, (title) => set({ title: title.slice(0, 160) })), textField("instructions", t("checkpoint.instructions"), draft.instructions, (instructions) => set({ instructions: instructions.slice(0, 20000) }))] });
  const submit = async () => {
    setBusy(true);
    // linię można w tym czasie przesunąć na schemacie: zapisujemy ustawienia, położenie zostaje świeże
    const saved = await save((fresh) => {
      const current = fresh.checkpoints?.find((c) => c.id === point.id);
      if (!current) return null;
      const next = { ...latest.current, after: current.after, title: latest.current.title.trim() || t("checkpoint.name") };
      return { ...fresh, checkpoints: fresh.checkpoints?.map((c) => (c.id === point.id ? next : c)) };
    });
    setBusy(false);
    return !!saved;
  };
  const remove = async () => {
    if (await save((fresh) => ({ ...fresh, checkpoints: (fresh.checkpoints ?? []).filter((c) => c.id !== point.id) }))) navigate(base, { replace: true });
  };

  return (
    <FormPage
      title={point.title || t("checkpoint.name")}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: process.name, to: base },
      ]}
      cancelTo={base}
      onSubmit={submit}
      autoSave={draft}
      busy={busy}
      errors={saveErrors}
      extraActions={
        <>
          <PresenceMark kind="process" id={process.id} />
          {/* bez pytania o potwierdzenie: linia to jeden klik z powrotem */}
          <Button variant="ghost" aria-label={t("checkpoint.remove", { name: point.title })} title={t("checkpoint.remove", { name: point.title })} onClick={() => void remove()}>
            <Trash2 size={14} aria-hidden />
          </Button>
        </>
      }
    >
      {notice}
      <div className="space-y-4" {...touch}>
        <Card>
          <div className="space-y-4">
            <TextField label={t("checkpoint.title")} value={draft.title} onCommit={(title) => set({ title: title.slice(0, 160) })} />
            <div className="space-y-1">
              <TextArea label={t("checkpoint.instructions")} value={draft.instructions} rows={5} onChange={(instructions) => set({ instructions: instructions.slice(0, 20000) })} />
              <p className="text-xs text-muted">{t("checkpoint.instructions_hint")}</p>
            </div>
            <div className="space-y-1">
              <span className="block text-sm text-muted">{t("checkpoint.agent")}</span>
              <div className="flex flex-wrap items-center gap-2">
                <PickerChoiceField labelHidden modalOnly label={t("checkpoint.agent")} source={agents} value={draft.agent_id} currentLabel={agent?.name} noneLabel={t("checkpoint.agent_default")} onChange={(agent_id) => set({ agent_id })} />
                {draft.agent_id && (
                  <Button variant="ghost" aria-label={t("checkpoint.agent_default")} title={t("checkpoint.agent_default")} onClick={() => set({ agent_id: null })}>
                    <X size={14} aria-hidden />
                  </Button>
                )}
              </div>
            </div>
            <div className="space-y-1">
              <ModelField label={t("checkpoint.model")} runtime={agent?.runtime ?? "claude-cli"} value={draft.model || null} defaultLabel={t("checkpoint.model_default")} onChange={(model) => set({ model: model ?? "" })} />
              <p className="text-xs text-muted">{t("checkpoint.model_hint")}</p>
            </div>
          </div>
        </Card>
        <Card>
          <AssigneesField value={draft.assignees} onChange={(assignees) => set({ assignees })} />
          <div className="mt-3">
            <Switch checked={draft.notify} onChange={(notify) => set({ notify })} label={t("checkpoint.notify")} />
          </div>
        </Card>
      </div>
    </FormPage>
  );
}

/** Podwidok punktu kontrolnego `/processes/:processId/checkpoints/:checkpointId`. */
export function CheckpointFormPage() {
  const t = useT();
  const { processId = "", checkpointId = "" } = useParams();
  const touched = useTouched();
  const navigate = useNavigate();
  const { process, error, saveErrors, save, conflict, stale, epoch, load, overwrite } = useProcess(processId, { dirty: touched.dirty });
  if (!process) return error ? <Alert>{error}</Alert> : null;
  const point = process.spec.checkpoints?.find((c) => c.id === checkpointId);
  if (!point) return <Alert>{t("checkpoint.not_found")}</Alert>;
  return (
    <CheckpointForm
      key={`${epoch}:${checkpointId}`}
      process={process}
      point={point}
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
