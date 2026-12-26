// SPDX-License-Identifier: LicenseRef-ABPM
/** Gałęzie bramki jako osobne sekcje w kolorze swojej strzałki na kanwie. */
import type { ReactNode } from "react";
import { InfoTip, InputField, Segmented, TextArea } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { useTheme } from "@/shared/theme";
import type { ForkDraft } from "./ForkFields";
import { BRANCH_COLORS } from "./nodes";
import { RULE_OPS, type Rule } from "./processApi";
import { SourceButton } from "./SourcePicker";
import { opLabel } from "./sourceExpr";

export type BranchMode = "always" | "ai" | "data";

export interface Branch {
  target: string;
  condition: string;
  rule: Rule;
  /** tylko „wszystkie naraz”: wybór dla tej gałęzi, bez wyboru wynika z tego, co ma wpisane */
  mode?: BranchMode;
}

export const branchMode = (b: Branch): BranchMode => b.mode ?? (b.rule.source ? "data" : b.condition.trim() ? "ai" : "always");

const patched = (branches: Branch[], i: number, part: Partial<Branch>) => branches.map((b, j) => (j === i ? { ...b, ...part } : b));

function Section({ index, name, title, children }: { index: number; name: string; title: string; children: ReactNode }) {
  const { resolved: theme } = useTheme();
  const palette = BRANCH_COLORS[theme];
  const color = palette[index % palette.length];
  return (
    <section role="group" aria-label={name} className="overflow-hidden rounded-lg border border-field" style={{ borderLeftColor: color, borderLeftWidth: 4 }}>
      <h3 className="flex items-center gap-2 border-b border-field px-3 py-2 text-sm font-medium" style={{ backgroundColor: `${color}1a` }}>
        <span aria-hidden className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: color }} />
        {title}
      </h3>
      <div className="space-y-2 p-3">{children}</div>
    </section>
  );
}

/** Warunek z danych: skąd wartość, porównanie i oczekiwana wartość. */
function RuleFields({ n, rule, onChange, empty }: { n: number; rule: Rule; onChange: (rule: Rule) => void; empty: string }) {
  const t = useT();
  return (
    <>
      <SourceButton label={t("process.gate.value_from", { n })} value={rule.source} allowConst={false} onChange={(source) => onChange({ ...rule, source })} />
      {rule.source ? (
        <div className="flex flex-wrap items-end gap-2">
          <Segmented label={t("process.gate.op", { n })} value={rule.op} onChange={(op) => onChange({ ...rule, op })} options={RULE_OPS.map((op) => ({ value: op, label: opLabel(op, t) }))} />
          <InputField className="min-w-40 flex-1" label={t("process.gate.value", { n })} value={rule.value} onChange={(value) => onChange({ ...rule, value })} />
        </div>
      ) : (
        <p className="text-xs text-muted">{empty}</p>
      )}
    </>
  );
}

/**
 * Bramka „jedną drogą”: warunki słowne (drogę wybiera AI) albo warunki z danych (porównanie bez AI). Gałąź bez
 * warunku to „w pozostałych przypadkach”.
 */
export function GateFields({ dataOnly, byData, setByData, branches, setBranches, question, setQuestion }: { dataOnly: boolean; byData: boolean; setByData: (v: boolean) => void; branches: Branch[]; setBranches: (v: Branch[]) => void; question: string; setQuestion: (v: string) => void }) {
  const t = useT();
  return (
    <>
      {branches.length > 0 && !dataOnly && (
        <Segmented
          label={t("process.gate.mode")}
          value={byData ? "data" : "ai"}
          onChange={(v) => setByData(v === "data")}
          options={[
            { value: "ai", label: t("process.gate.mode_ai") },
            { value: "data", label: t("process.gate.mode_data") },
          ]}
        />
      )}
      {!byData && !dataOnly && <TextArea label={t("process.instructions.gate")} value={question} onChange={setQuestion} rows={2} />}
      <div className="space-y-3">
        <p className="text-sm text-muted">{t("process.gate.branches")}</p>
        {branches.length === 0 && <p className="text-sm text-muted">{t("process.gate.no_branches")}</p>}
        {branches.map((b, i) => (
          <Section key={i} index={i} name={t("process.gate.way_to", { name: b.target })} title={t("process.gate.way_to", { name: b.target })}>
            {byData ? (
              <RuleFields n={i + 1} rule={b.rule} onChange={(rule) => setBranches(patched(branches, i, { rule }))} empty={t("process.gate.otherwise")} />
            ) : (
              <InputField label={t("process.gate.condition", { n: i + 1 })} value={b.condition} placeholder={t("process.gate.otherwise")} onChange={(condition) => setBranches(patched(branches, i, { condition }))} />
            )}
          </Section>
        ))}
      </div>
    </>
  );
}

/** Bramka „wszystkimi naraz”: każda gałąź ma nazwę i osobno wybrane, kiedy rusza. */
export function ForkBranches({ dataOnly, branches, setBranches, draft, setDraft, agents }: { dataOnly: boolean; branches: Branch[]; setBranches: (v: Branch[]) => void; draft: ForkDraft; setDraft: (d: ForkDraft) => void; agents: number }) {
  const t = useT();
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-1 text-sm text-muted">
        {t("process.fork.branches")}
        <InfoTip label={t("process.fork.branches")} text={t("process.fork.cost", { count: agents })} />
      </div>
      {branches.length === 0 && <p className="text-sm text-muted">{t("process.gate.no_branches")}</p>}
      {branches.map((b, i) => {
        const n = i + 1;
        const mode = branchMode(b);
        return (
          <Section key={i} index={i} name={t("process.fork.branch_default", { n })} title={t("process.gate.way_to", { name: b.target })}>
            <InputField
              label={t("process.fork.branch_name", { n })}
              value={draft.names[i] ?? ""}
              placeholder={t("process.fork.branch_default", { n })}
              onChange={(v) => setDraft({ ...draft, names: branches.map((_, k) => (k === i ? v : (draft.names[k] ?? ""))) })}
            />
            <Segmented
              label={t("process.fork.when", { n })}
              value={mode}
              onChange={(v) => setBranches(patched(branches, i, { mode: v as BranchMode }))}
              options={[
                { value: "always", label: t("process.fork.mode_always") },
                ...(dataOnly && mode !== "ai" ? [] : [{ value: "ai", label: t("process.gate.mode_ai") }]),
                { value: "data", label: t("process.gate.mode_data") },
              ]}
            />
            {mode === "ai" && <InputField label={t("process.gate.condition", { n })} value={b.condition} placeholder={t("process.fork.condition_placeholder")} required onChange={(condition) => setBranches(patched(branches, i, { condition, mode }))} />}
            {mode === "data" && <RuleFields n={n} rule={b.rule} onChange={(rule) => setBranches(patched(branches, i, { rule, mode }))} empty={t("process.fork.no_value")} />}
          </Section>
        );
      })}
    </div>
  );
}
