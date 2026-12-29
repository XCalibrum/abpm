// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot, LayoutDashboard, Sparkles, Wand2, Workflow, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Card, ModelField, Segmented } from "@/modules/design_system";
import { EFFORTS } from "@/modules/agents/agentsApi";
import { useT } from "@/shared/i18n";
import { KEYS } from "./api";
import type { PaneProps } from "./RuntimeTabs";

const RUNTIMES = ["claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"] as const;
const CLAUDE_ALIASES = ["sonnet", "opus", "haiku"];
/** Klucz modelu domyślnego każdego wykonawcy (ten sam co w zakładce wykonawcy). */
const DEFAULT_MODEL_KEY: Record<string, string> = {
  "claude-cli": KEYS.defaultModel,
  "copilot-cli": KEYS.copilotModel,
  "cursor-cli": KEYS.cursorModel,
  "openai-compatible": KEYS.openaiModel,
};

const EFFORT_OPTIONS_VALUES = ["", ...EFFORTS] as const;

const str = (items: PaneProps["items"], key: string) => String(items[key]?.value ?? "").trim();

/** Model, którego naprawdę użyje wykonawca: wybrany albo domyślny wykonawcy (jak `assist_choice` w backendzie). */
function effectiveModel(items: PaneProps["items"], runtime: string, model: string): string {
  const chosen = runtime !== "claude-cli" && CLAUDE_ALIASES.includes(model) ? "" : model;
  return chosen || str(items, DEFAULT_MODEL_KEY[runtime] ?? KEYS.defaultModel);
}

/** Widoczna etykieta nad kontrolką, neutralna jak etykiety pól tekstowych. */
function Labeled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-1">
      <span aria-hidden className="text-sm text-muted">
        {label}
      </span>
      {children}
    </div>
  );
}

function Use({ id, children, icon: Icon, title, hint, runtime, model }: { id: string; children: ReactNode; icon: LucideIcon; title: string; hint: string; runtime: string; model: string }) {
  const t = useT();
  return (
    <section aria-labelledby={id} className="space-y-3 border-t border-border pt-4 first:border-t-0 first:pt-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={id} className="flex items-center gap-2 text-sm font-semibold">
          <Icon size={16} aria-hidden className="text-accent" />
          {title}
        </h3>
        <span className="rounded-full bg-accent/10 px-2.5 py-0.5 text-xs text-accent" data-testid={`${id}-uses`}>
          {t(`agent.runtime.${runtime}`)} · {model || t("settings.ai.no_model")}
        </span>
      </div>
      <p className="text-xs text-muted">{hint}</p>
      {children}
    </section>
  );
}

/**
 * Modele AI: kto i jakim modelem pracuje w pięciu miejscach (czwarte i piąte: agent od stylów i pomocnik w edytorze strony). Nowi agenci (wykonawca i jego model domyślny),
 * Asystent AI (pola tekstowe, podpowiedzi) i AI poola systemowego (praca AI w przebiegu procesu).
 * Przy każdym miejscu widać wykonawcę i model, których XBPM faktycznie użyje.
 */
export function AiModelsCard({ items, errors, save }: PaneProps) {
  const t = useT();
  const runtimeOptions = RUNTIMES.map((r) => ({ value: r, label: t(`agent.runtime.${r}`) }));

  const agentRuntime = str(items, KEYS.defaultRuntime) || "claude-cli";
  const agentModelKey = DEFAULT_MODEL_KEY[agentRuntime] ?? KEYS.defaultModel;
  const agentModel = str(items, agentModelKey);

  const assistRuntime = str(items, KEYS.assistRuntime) || "claude-cli";
  const assistModel = str(items, KEYS.assistModel);
  const assistUses = effectiveModel(items, assistRuntime, assistModel);

  const processRuntime = str(items, KEYS.processRuntime);
  const processModel = str(items, KEYS.processModel);
  const processUses = processRuntime ? effectiveModel(items, processRuntime, processModel) : assistUses;

  const styleRuntime = str(items, KEYS.styleRuntime);
  const styleModel = str(items, KEYS.styleModel);
  const styleUses = styleRuntime ? effectiveModel(items, styleRuntime, styleModel) : assistUses;

  const helperRuntime = str(items, KEYS.pageHelperRuntime);
  const helperModel = str(items, KEYS.pageHelperModel);
  const helperUses = helperRuntime ? effectiveModel(items, helperRuntime, helperModel) : assistUses;

  const runtimeDefault = (runtime: string) => {
    const model = str(items, DEFAULT_MODEL_KEY[runtime] ?? KEYS.defaultModel);
    return model ? t("settings.ai.runtime_default_named", { model }) : t("settings.ai.runtime_default");
  };
  // zmiana wykonawcy czyści model: nazwa modelu jednego wykonawcy nie pasuje do innego
  const pickRuntime = (runtimeKey: string, modelKey: string) => async (value: string) => {
    if (await save(runtimeKey, value)) void save(modelKey, "");
  };
  const effortField = (key: string, label: string) => (
    <Labeled label={label}>
      <Segmented
        label={label}
        tone="warning"
        value={str(items, key)}
        onChange={(v) => void save(key, v)}
        options={EFFORT_OPTIONS_VALUES.map((e) => ({ value: e, label: t(e ? `agent.effort.${e}` : "agent.effort.default") }))}
      />
    </Labeled>
  );
  const err = (...keys: string[]) => keys.map((k) => errors[k]).find(Boolean);

  return (
    <Card title={t("settings.ai")} icon={Sparkles} collapseKey="settings-ai">
      <div className="space-y-4">
        <Use id="ai-new-agents" icon={Bot} title={t("settings.ai.new_agents")} hint={t("settings.ai.new_agents.hint")} runtime={agentRuntime} model={agentModel}>
          <Labeled label={t("settings.ai.new_agents.runtime")}>
            <Segmented label={t("settings.ai.new_agents.runtime")} tone="accent" value={agentRuntime} onChange={(v) => void save(KEYS.defaultRuntime, v)} options={runtimeOptions} />
          </Labeled>
          <ModelField label={t("settings.ai.new_agents.model", { runtime: t(`agent.runtime.${agentRuntime}`) })} runtime={agentRuntime} value={agentModel || null} onChange={(m) => void save(agentModelKey, m ?? "")} error={err(KEYS.defaultRuntime, agentModelKey)} />
          {effortField(KEYS.defaultEffort, t("settings.ai.new_agents.effort"))}
        </Use>

        <Use id="ai-assist" icon={Sparkles} title={t("settings.ai.assist")} hint={t("settings.ai.assist.hint")} runtime={assistRuntime} model={assistUses}>
          <Labeled label={t("settings.ai.assist.runtime")}>
            <Segmented label={t("settings.ai.assist.runtime")} tone="accent" value={assistRuntime} onChange={(v) => void pickRuntime(KEYS.assistRuntime, KEYS.assistModel)(v)} options={runtimeOptions} />
          </Labeled>
          <ModelField label={t("settings.ai.assist.model")} runtime={assistRuntime} value={assistModel || null} defaultLabel={runtimeDefault(assistRuntime)} onChange={(m) => void save(KEYS.assistModel, m ?? "")} error={err(KEYS.assistRuntime, KEYS.assistModel)} />
          {effortField(KEYS.assistEffort, t("settings.ai.assist.effort"))}
        </Use>

        <Use id="ai-process" icon={Workflow} title={t("settings.ai.process")} hint={t("settings.ai.process.hint")} runtime={processRuntime || assistRuntime} model={processUses}>
          <Labeled label={t("settings.ai.process.runtime")}>
            <Segmented
              label={t("settings.ai.process.runtime")}
              tone="accent"
              value={processRuntime || "__assist"}
              onChange={(v) => void pickRuntime(KEYS.processRuntime, KEYS.processModel)(v === "__assist" ? "" : v)}
              options={[{ value: "__assist", label: t("settings.ai.same_as_assist") }, ...runtimeOptions]}
            />
          </Labeled>
          {processRuntime && (
            <>
            <ModelField label={t("settings.ai.process.model")} runtime={processRuntime} value={processModel || null} defaultLabel={runtimeDefault(processRuntime)} onChange={(m) => void save(KEYS.processModel, m ?? "")} error={err(KEYS.processRuntime, KEYS.processModel)} />
            {effortField(KEYS.processEffort, t("settings.ai.process.effort"))}
            </>
          )}
          {!processRuntime && err(KEYS.processRuntime) && <p className="text-xs text-danger">{err(KEYS.processRuntime)}</p>}
        </Use>

        <Use id="ai-style" icon={Wand2} title={t("settings.ai.style")} hint={t("settings.ai.style.hint")} runtime={styleRuntime || assistRuntime} model={styleUses}>
          <Labeled label={t("settings.ai.style.runtime")}>
            <Segmented
              label={t("settings.ai.style.runtime")}
              tone="accent"
              value={styleRuntime || "__assist"}
              onChange={(v) => void pickRuntime(KEYS.styleRuntime, KEYS.styleModel)(v === "__assist" ? "" : v)}
              options={[{ value: "__assist", label: t("settings.ai.same_as_assist") }, ...runtimeOptions]}
            />
          </Labeled>
          {styleRuntime && (
            <>
              <ModelField label={t("settings.ai.style.model")} runtime={styleRuntime} value={styleModel || null} defaultLabel={runtimeDefault(styleRuntime)} onChange={(m) => void save(KEYS.styleModel, m ?? "")} error={err(KEYS.styleRuntime, KEYS.styleModel)} />
              {effortField(KEYS.styleEffort, t("settings.ai.style.effort"))}
            </>
          )}
          {!styleRuntime && err(KEYS.styleRuntime) && <p className="text-xs text-danger">{err(KEYS.styleRuntime)}</p>}
        </Use>

        <Use id="ai-helper" icon={LayoutDashboard} title={t("settings.ai.page_helper")} hint={t("settings.ai.page_helper.hint")} runtime={helperRuntime || assistRuntime} model={helperUses}>
          <Labeled label={t("settings.ai.page_helper.runtime")}>
            <Segmented
              label={t("settings.ai.page_helper.runtime")}
              tone="accent"
              value={helperRuntime || "__assist"}
              onChange={(v) => void pickRuntime(KEYS.pageHelperRuntime, KEYS.pageHelperModel)(v === "__assist" ? "" : v)}
              options={[{ value: "__assist", label: t("settings.ai.same_as_assist") }, ...runtimeOptions]}
            />
          </Labeled>
          {helperRuntime && (
            <>
              <ModelField label={t("settings.ai.page_helper.model")} runtime={helperRuntime} value={helperModel || null} defaultLabel={runtimeDefault(helperRuntime)} onChange={(m) => void save(KEYS.pageHelperModel, m ?? "")} error={err(KEYS.pageHelperRuntime, KEYS.pageHelperModel)} />
              {effortField(KEYS.pageHelperEffort, t("settings.ai.page_helper.effort"))}
            </>
          )}
          {!helperRuntime && err(KEYS.pageHelperRuntime) && <p className="text-xs text-danger">{err(KEYS.pageHelperRuntime)}</p>}
        </Use>
      </div>
    </Card>
  );
}
