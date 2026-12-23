// SPDX-License-Identifier: LicenseRef-ABPM
import { InfoTip, InputField, Segmented, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

export interface ForkDraft {
  names: string[];
  transaction: boolean;
  timeout: string;
}

/** Ustawienia „Rozdziel”: nazwy gałęzi i opcjonalna transakcja na zapisywanych rekordach. */
export function ForkFields({ targets, draft, setDraft, effects, agents }: { targets: string[]; draft: ForkDraft; setDraft: (d: ForkDraft) => void; effects: string[]; agents: number }) {
  const t = useT();
  return (
    <>
      <fieldset className="space-y-2">
        <legend className="mb-1 flex items-center gap-1 text-sm text-muted">
          {t("process.fork.branches")}
          <InfoTip label={t("process.fork.branches")} text={t("process.fork.cost", { count: agents })} />
        </legend>
        {targets.length === 0 && <p className="text-sm text-muted">{t("process.gate.no_branches")}</p>}
        {targets.map((target, i) => (
          <InputField
            key={i}
            label={t("process.fork.branch_name", { n: i + 1, name: target })}
            value={draft.names[i] ?? ""}
            placeholder={t("process.fork.branch_default", { n: i + 1 })}
            onChange={(v) => setDraft({ ...draft, names: targets.map((_, k) => (k === i ? v : (draft.names[k] ?? ""))) })}
          />
        ))}
      </fieldset>
      <div className="space-y-2">
        <div className="flex items-center gap-1">
          <Switch checked={draft.transaction} onChange={(transaction) => setDraft({ ...draft, transaction })} label={t("process.fork.transaction")} />
          <InfoTip label={t("process.fork.transaction")} text={t("process.fork.transaction_info")} />
        </div>
        {draft.transaction && (
          <>
            <InputField className="max-w-xs" type="number" label={t("process.fork.timeout")} value={draft.timeout} onChange={(timeout) => setDraft({ ...draft, timeout })} />
            {effects.length > 0 && (
              <p role="note" className="text-sm text-warning">
                {t("process.fork.effects", { names: effects.join(", ") })}
              </p>
            )}
          </>
        )}
      </div>
    </>
  );
}

export function JoinFields({ mode, setMode }: { mode: "all" | "first"; setMode: (m: "all" | "first") => void }) {
  const t = useT();
  return (
    <Segmented
      label={t("process.join.mode")}
      value={mode}
      onChange={(v) => setMode(v === "first" ? "first" : "all")}
      options={[
        { value: "all", label: t("process.join.all") },
        { value: "first", label: t("process.join.first") },
      ]}
    />
  );
}
