// SPDX-License-Identifier: LicenseRef-ABPM
import { Copy, Cpu, FlaskConical, Stethoscope, Wrench } from "lucide-react";
import { agentSource } from "@/modules/agents/agentsApi";
import { Card, EntityFilter, Switch, TextField } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { useT } from "@/shared/i18n";
import { KEYS } from "./api";
import type { PaneProps } from "./RuntimeTabs";

const AGENT_SOURCE = agentSource();

/** Wszystko, co ma obniżać koszt i liczbę błędów procesów: włącza się w jednym miejscu. */
export function OptimizationTab({ items, errors, save }: PaneProps) {
  const t = useT();
  const error = (key: string) => errors[key] && <p className="text-xs text-danger">{errors[key]}</p>;
  const toggle = (key: string, label: string, fallback: boolean, info?: string) => (
    <>
      <Switch checked={fallback ? items[key]?.value !== false : items[key]?.value === true} onChange={(v) => void save(key, v)} label={label} info={info} />
      {error(key)}
    </>
  );
  const number = (key: string, label: string) => (
    <TextField type="number" label={label} value={String(items[key]?.value ?? "")} onCommit={(v) => void save(key, Number.parseInt(v, 10))} error={errors[key]} />
  );
  return (
    <>
      <Card title={t("settings.optimization.doctor")} icon={Stethoscope} collapseKey="settings-doctor">
        {number(KEYS.doctorAfterRuns, t("settings.doctor_after_runs"))}
      </Card>
      <Card title={t("settings.optimization.compiler")} icon={Cpu} collapseKey="settings-compiler" info={t("settings.compiler.info")}>
        {toggle(KEYS.compilerEnabled, t("settings.compiler.enabled"), false)}
        {items[KEYS.compilerEnabled]?.value === true && number(KEYS.compilerMinTraces, t("settings.compiler.min_traces"))}
      </Card>
      <Card title={t("settings.fork")} icon={Copy} collapseKey="settings-fork">
        {toggle(KEYS.forkEnabled, t("settings.fork.enabled"), false, t("settings.fork.info"))}
      </Card>
      <Card title={t("settings.optimization.repair")} icon={Wrench} collapseKey="settings-repair">
        {toggle(KEYS.repairEnabled, t("settings.repair_enabled"), true)}
        <EntityFilter label={t("settings.repair_agent")} source={AGENT_SOURCE} value={String(items[KEYS.repairAgent]?.value ?? "")} onChange={(id) => void save(KEYS.repairAgent, id)} noneLabel={t("settings.repair_agent.none")} />
        {error(KEYS.repairAgent)}
      </Card>
      <AdvancedOnly>
        <Card title={t("settings.optimization.twin")} icon={FlaskConical} collapseKey="settings-twin" info={t("settings.twin.info")}>
          {toggle(KEYS.twinEnabled, t("settings.twin.enabled"), false)}
        </Card>
      </AdvancedOnly>
    </>
  );
}
