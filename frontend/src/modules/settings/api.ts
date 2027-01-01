// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";

export interface SettingItem {
  key: string;
  kind: "choice" | "bool" | "int" | "path" | "url" | "text";
  value: unknown;
  default: unknown;
  advanced: boolean;
  choices?: string[];
  minimum?: number;
  maximum?: number;
}

export interface CliStatus {
  installed: boolean;
  ready: boolean;
  path: string | null;
  version: string | null;
  logged_in: boolean;
  auth_method: string | null;
  subscription: string | null;
  problem: string | null;
}

export const KEYS = {
  logo: "ui.logo",
  barrier: "immunity.barrier",
  defaultModel: "agents.default_model",
  maxParallel: "runtime.max_parallel_runs",
  limitsEnabled: "runtime.limits_enabled",
  timeout: "runtime.run_timeout_minutes",
  cliPath: "runtime.claude_cli_path",
  liveAgentLog: "ui.live_agent_log",
  forkEnabled: "runtime.fork_enabled",
  compilerEnabled: "compiler.enabled",
  compilerMinTraces: "compiler.min_traces",
  relationsEnabled: "relations.agent_enabled",
  relationsRuntime: "relations.agent_runtime",
  relationsModel: "relations.agent_model",
  relationsPerRound: "relations.agent_per_round",
  relationsDaily: "relations.agent_daily_limit",
  twinEnabled: "twin.enabled",
  openaiUrl: "runtime.openai_base_url",
  openaiCredential: "runtime.openai_credential_id",
  openaiModel: "runtime.openai_default_model",
  openaiContext: "runtime.openai_context_size",
  copilotPath: "runtime.copilot_cli_path",
  copilotModel: "runtime.copilot_default_model",
  cursorPath: "runtime.cursor_cli_path",
  cursorModel: "runtime.cursor_default_model",
  openhandsPython: "runtime.openhands_python",
  openhandsMaxIterations: "runtime.openhands_max_iterations",
  defaultRuntime: "agents.default_runtime",
  defaultErrorProcess: "processes.default_error_process_id",
  maxParallelBranches: "processes.max_parallel_branches",
  libraryMaxMb: "library.max_file_mb",
  libraryDays: "library.retention_days",
  repairEnabled: "repair.enabled",
  doctorAfterRuns: "processes.doctor_after_runs",
  resultsAiDigest: "results.ai_digest",
  repairAgent: "repair.agent_id",
  embeddingModel: "objects.embedding_model",
  bridgeEnabled: "triggers.bridge_enabled",
  packsOnline: "packs.online",
  bridgeUrl: "triggers.bridge_url",
  assistRuntime: "runtime.assist_runtime",
  assistModel: "runtime.assist_model",
  queryGuides: "services.query_guides",
  processRuntime: "processes.system_runtime",
  processModel: "processes.system_model",
  defaultEffort: "agents.default_effort",
  graphicsStyle: "agents.graphics_style",
  assistEffort: "runtime.assist_effort",
  processEffort: "processes.system_effort",
  styleRuntime: "pages.style_runtime",
  styleModel: "pages.style_model",
  styleEffort: "pages.style_effort",
  pageHelperRuntime: "pages.helper_runtime",
  pageHelperModel: "pages.helper_model",
  pageHelperEffort: "pages.helper_effort",
  extEnabled: "external_api.enabled",
  extBridge: "external_api.bridge",
  extChannelsDesktop: "external_api.channels.desktop",
  extChannelsMail: "external_api.channels.mail",
  extChannelsSalesforce: "external_api.channels.salesforce",
  extDesktopWebBridge: "external_api.desktop.web_bridge",
  extDesktopTasks: "external_api.desktop.tasks",
  extDesktopFiles: "external_api.desktop.files",
  extDesktopAgents: "external_api.desktop.agents",
  extChannelsMobile: "external_api.channels.mobile",
  extMobileTasks: "external_api.mobile.tasks",
  extMobileFiles: "external_api.mobile.files",
  extMobileAgents: "external_api.mobile.agents",
  extMobilePush: "external_api.mobile.push",
  extWebUrl: "external_api.web_url",
  extCors: "external_api.cors_origins",
  extRedirectsOutlook: "external_api.redirects.xbpm-outlook",
  extRedirectsGmail: "external_api.redirects.xbpm-gmail",
  extRedirectsSalesforce: "external_api.redirects.xbpm-salesforce",
} as const;

/** Ustawienia systemowe: wczytanie, zapis jednej wartości, błędy per klucz. */
export function useSettings() {
  const [items, setItems] = useState<Record<string, SettingItem>>({});
  const [loadError, setLoadError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string | null>>({});

  useEffect(() => {
    const ctrl = new AbortController();
    api<{ items: SettingItem[] }>("/settings", { signal: ctrl.signal }).then(
      (r) => setItems(Object.fromEntries(r.items.map((i) => [i.key, i]))),
      (e: unknown) => {
        if ((e as Error).name !== "AbortError") setLoadError(humanMessage(e));
      },
    );
    return () => ctrl.abort();
  }, []);

  const save = useCallback(async (key: string, value: unknown) => {
    try {
      const item = await api<SettingItem>(`/settings/${encodeURIComponent(key)}`, { method: "PUT", body: { value } });
      setItems((prev) => ({ ...prev, [key]: item }));
      setErrors((prev) => ({ ...prev, [key]: null }));
      return true;
    } catch (e) {
      setErrors((prev) => ({ ...prev, [key]: humanMessage(e) }));
      return false;
    }
  }, []);

  return { items, loadError, errors, save };
}

/** Które integracje aplikacji są włączone (Ustawienia → System → „Aplikacje zewnętrzne”): wyłączony kanał nie jest wybierany w procesie. */
export function useChannelKinds(): Record<"desktop" | "mail" | "salesforce" | "mobile", boolean> {
  return channelKinds(useSettings().items);
}

export function channelKinds(items: Record<string, SettingItem>): Record<"desktop" | "mail" | "salesforce" | "mobile", boolean> {
  return {
    desktop: items[KEYS.extChannelsDesktop]?.value === true,
    mail: items[KEYS.extChannelsMail]?.value === true,
    salesforce: items[KEYS.extChannelsSalesforce]?.value === true,
    mobile: items[KEYS.extChannelsMobile]?.value === true,
  };
}

/** Stan CLI na serwerze (`/settings/<claude-cli|copilot-cli|cursor-cli>`). */
export type StatusSource = "claude-cli" | "copilot-cli" | "cursor-cli" | "openhands";

export function useCliStatus(cli: StatusSource = "claude-cli") {
  const [status, setStatus] = useState<CliStatus | null>(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const check = useCallback(async () => {
    setChecking(true);
    setError(null);
    try {
      setStatus(await api<CliStatus>(`/settings/${cli}`));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setChecking(false);
    }
  }, [cli]);
  useEffect(() => {
    void check();
  }, [check]);
  return { status, checking, error, check };
}
