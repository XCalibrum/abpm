// SPDX-License-Identifier: LicenseRef-ABPM
import { InfoTip, InputField, Segmented, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

export interface ForkDraft {
  names: string[];
  transaction: boolean;
  timeout: string;
}

/** Transakcja bramki „wszystkimi naraz” na zapisywanych rekordach (gałęzie są w ``BranchSections``). */
export function ForkFields({ draft, setDraft, effects }: { draft: ForkDraft; setDraft: (d: ForkDraft) => void; effects: string[] }) {
  const t = useT();
  return (
    <>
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
