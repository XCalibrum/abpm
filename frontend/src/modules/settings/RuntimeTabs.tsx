// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot, CheckCircle2, Cloud, Cpu, MousePointer2, Network, Palette, RefreshCw, Terminal, TriangleAlert, Wrench, type LucideIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Octopus } from "@/modules/agents/Octopus";
import { ACCESSORIES, EYES, lookKey, lookOf, looksFromSettings, type OctopusAccessory, type OctopusEyes, type Runtime } from "@/modules/agents/octopusLook";
import { Button, Card, ModelField, Segmented, Switch, TextField } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { api } from "@/shared/api";
import type { Credential } from "@/modules/services/credentialKinds";
import { CredentialPicker } from "@/modules/services/CredentialPicker";
import { useT } from "@/shared/i18n";
import { KEYS, useCliStatus, type SettingItem, type StatusSource } from "./api";

export interface PaneProps {
  items: Record<string, SettingItem>;
  errors: Record<string, string | null>;
  save: (key: string, value: unknown) => Promise<boolean>;
}

const text = (items: PaneProps["items"], key: string) => String(items[key]?.value ?? "");

/** Stan CLI na serwerze (wersja, logowanie) + sprawdzenie na żądanie; ścieżka pliku w widoku zaawansowanym. */
function CliCard({ cli, title, icon, pathKey, pathLabel, children, ...pane }: PaneProps & { cli: StatusSource; title: string; icon: LucideIcon; pathKey: string; pathLabel: string; children?: ReactNode }) {
  const t = useT();
  const mayPath = useCurrentUser().can("server.execute");
  const { status, checking, error, check } = useCliStatus(cli);
  const problem = error ?? status?.problem ?? null;
  return (
    <Card title={title} icon={icon}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        {status?.ready && !error ? (
          <p className="flex items-center gap-2 text-sm" data-testid={`${cli}-status`}>
            <CheckCircle2 size={16} className="text-success" aria-hidden />
            {t("settings.cli.ready", { version: status.version ?? "?" })}
            {status.subscription && <span className="text-muted">· {status.subscription}</span>}
          </p>
        ) : problem ? (
          <p role="alert" className="flex items-start gap-2 text-sm text-warning" data-testid={`${cli}-status`}>
            <TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />
            {problem}
          </p>
        ) : (
          <p className="text-sm text-muted">{t("common.loading")}</p>
        )}
        <Button onClick={() => void check()} busy={checking} aria-label={`${t("settings.cli.check")}: ${title}`}>
          <RefreshCw size={14} aria-hidden className={checking ? "animate-spin" : undefined} />
          {t("settings.cli.check")}
        </Button>
      </div>
      <AdvancedOnly>
        {status?.path && (
          <p className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="text-muted">{t("settings.cli.path_found")}</span>
            <code className="break-all font-mono text-xs">{status.path}</code>
          </p>
        )}
        {mayPath && <TextField label={pathLabel} value={text(pane.items, pathKey)} placeholder={t("settings.cli_path_auto")} onCommit={(v) => void pane.save(pathKey, v.trim())} error={pane.errors[pathKey]} />}
        {children}
      </AdvancedOnly>
    </Card>
  );
}

/** Model domyślny wykonawcy: używany przez agentów, którzy nie mają własnego modelu. */
function DefaultModelCard({ runtime, modelKey, items, errors, save, children }: PaneProps & { runtime: string; modelKey: string; children?: ReactNode }) {
  const t = useT();
  const value = text(items, modelKey);
  return (
    <Card title={t("settings.default_model")} icon={Bot}>
      <ModelField label={t("settings.default_model")} runtime={runtime} value={value || null} onChange={(m) => void save(modelKey, m ?? "")} error={errors[modelKey]} />
      {children}
    </Card>
  );
}

/** Wygląd ośmiornicy wszystkich agentów danego wykonawcy: strona agenta, Zatoka i czat pokazują ten sam. */
function OctopusLookCard({ runtime, items, errors, save }: PaneProps & { runtime: Runtime }) {
  const t = useT();
  const look = lookOf(looksFromSettings(Object.values(items)), runtime);
  const keys = { accessory: lookKey(runtime, "accessory"), eyes: lookKey(runtime, "eyes") };
  return (
    <Card title={t("settings.octopus_look")} icon={Palette}>
      <div className="flex flex-wrap items-center gap-6">
        <Octopus color="blue" skills={0} tools={0} knowledge={0} accessory={look.accessory} eyes={look.eyes} className="w-28 shrink-0" />
        <div className="flex min-w-0 flex-1 flex-col gap-3">
          <div className="flex flex-col items-start gap-1">
            <span aria-hidden className="text-sm text-muted">
              {t("settings.octopus_look.accessory")}
            </span>
            <Segmented<OctopusAccessory>
              label={`${t("settings.octopus_look.accessory")}: ${t(`agent.runtime.${runtime}`)}`}
              value={look.accessory}
              onChange={(v) => void save(keys.accessory, v)}
              options={ACCESSORIES.map((a) => ({ value: a, label: t(`octopus.accessory.${a}`) }))}
            />
          </div>
          <div className="flex flex-col items-start gap-1">
            <span aria-hidden className="text-sm text-muted">
              {t("settings.octopus_look.eyes")}
            </span>
            <Segmented<OctopusEyes>
              label={`${t("settings.octopus_look.eyes")}: ${t(`agent.runtime.${runtime}`)}`}
              value={look.eyes}
              onChange={(v) => void save(keys.eyes, v)}
              options={EYES.map((e) => ({ value: e, label: t(`octopus.eyes.${e}`) }))}
            />
          </div>
          {(errors[keys.accessory] || errors[keys.eyes]) && <p className="text-xs text-danger">{errors[keys.accessory] ?? errors[keys.eyes]}</p>}
        </div>
      </div>
    </Card>
  );
}

export function ClaudePane(pane: PaneProps) {
  const t = useT();
  return (
    <>
      <CliCard {...pane} cli="claude-cli" title={t("settings.cli")} icon={Terminal} pathKey={KEYS.cliPath} pathLabel={t("settings.cli_path")} />
      <DefaultModelCard {...pane} runtime="claude-cli" modelKey={KEYS.defaultModel} />
      <Card title={t("settings.fork")} icon={Network}>
        <Switch
          checked={pane.items[KEYS.forkEnabled]?.value === true}
          onChange={(v) => void pane.save(KEYS.forkEnabled, v)}
          label={t("settings.fork.enabled")}
          info={t("settings.fork.info")}
        />
        {pane.errors[KEYS.forkEnabled] && <p className="text-xs text-danger">{pane.errors[KEYS.forkEnabled]}</p>}
      </Card>
      <OctopusLookCard {...pane} runtime="claude-cli" />
    </>
  );
}

export function CopilotPane(pane: PaneProps) {
  const t = useT();
  return (
    <>
      <CliCard {...pane} cli="copilot-cli" title={t("settings.copilot")} icon={Cpu} pathKey={KEYS.copilotPath} pathLabel={t("settings.copilot.path")} />
      <DefaultModelCard {...pane} runtime="copilot-cli" modelKey={KEYS.copilotModel}>
        <p className="text-xs text-muted">{t("settings.copilot.note")}</p>
      </DefaultModelCard>
      <OctopusLookCard {...pane} runtime="copilot-cli" />
    </>
  );
}

export function CursorPane(pane: PaneProps) {
  const t = useT();
  return (
    <>
      <CliCard {...pane} cli="cursor-cli" title={t("settings.cursor")} icon={MousePointer2} pathKey={KEYS.cursorPath} pathLabel={t("settings.cursor.path")} />
      <DefaultModelCard {...pane} runtime="cursor-cli" modelKey={KEYS.cursorModel}>
        <p className="text-xs text-muted">{t("settings.cursor.note")}</p>
      </DefaultModelCard>
      <OctopusLookCard {...pane} runtime="cursor-cli" />
    </>
  );
}

export function OpenAiPane(pane: PaneProps) {
  const t = useT();
  const { items, errors, save } = pane;
  const [credentials, setCredentials] = useState<Credential[]>([]);
  useEffect(() => {
    api<{ items: Credential[] }>("/credentials?limit=100").then((r) => setCredentials(r.items), () => setCredentials([]));
  }, []);
  return (
    <>
      <Card title={t("settings.openai")} icon={Cloud}>
        <TextField label={t("settings.openai.url")} value={text(items, KEYS.openaiUrl)} placeholder="https://api.openai.com/v1" onCommit={(v) => void save(KEYS.openaiUrl, v.trim())} error={errors[KEYS.openaiUrl]} />
        <CredentialPicker label={t("settings.openai.credential")} value={text(items, KEYS.openaiCredential) || null} creds={credentials} onChange={(v) => void save(KEYS.openaiCredential, v ?? "")} />
        {errors[KEYS.openaiCredential] && <p className="text-xs text-danger">{errors[KEYS.openaiCredential]}</p>}
        <TextField
          type="number"
          label={t("settings.openai.context")}
          value={text(items, KEYS.openaiContext)}
          onCommit={(v) => void save(KEYS.openaiContext, Number.parseInt(v || "0", 10))}
          error={errors[KEYS.openaiContext]}
        />
        <p className="text-xs text-muted">{t("settings.openai.context.hint")}</p>
      </Card>
      <CliCard {...pane} cli="openhands" title={t("settings.openhands")} icon={Wrench} pathKey={KEYS.openhandsPython} pathLabel={t("settings.openhands.path")}>
        <TextField
          type="number"
          label={t("settings.openhands.max_iterations")}
          value={text(items, KEYS.openhandsMaxIterations)}
          onCommit={(v) => void save(KEYS.openhandsMaxIterations, Number.parseInt(v, 10))}
          error={errors[KEYS.openhandsMaxIterations]}
        />
      </CliCard>
      {/* zmiana adresu albo klucza → ponowne pobranie listy modeli */}
      <DefaultModelCard key={`${text(items, KEYS.openaiUrl)}|${text(items, KEYS.openaiCredential)}`} {...pane} runtime="openai-compatible" modelKey={KEYS.openaiModel}>
        <p className="flex items-start gap-2 rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-xs text-warning">
          <TriangleAlert size={14} className="mt-0.5 shrink-0" aria-hidden />
          {t("settings.openai.note")}
        </p>
      </DefaultModelCard>
      <OctopusLookCard {...pane} runtime="openai-compatible" />
    </>
  );
}
