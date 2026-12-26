// SPDX-License-Identifier: LicenseRef-ABPM
import { InfoTip } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

/** Wyrok kroku „Wynik z dowodem” (`proof` przy kroku przebiegu). Brak = krok bez sprawdzania. */
export interface StepProofResult {
  confirmed?: number;
  unchecked?: number;
  unproven_count?: number;
  unproven?: { text: string; reason: string }[];
  /** `none` bez poprawki, `done` przyjęta, `rejected` nie lepsza, `failed` nieudana */
  fix?: "none" | "done" | "rejected" | "failed";
  fix_error?: string;
  /** sprawdzenie zawiodło, wynik przeszedł bez wyroku */
  failed?: boolean;
}

export function StepProof({ proof }: { proof: StepProofResult | null | undefined }) {
  const t = useT();
  if (!proof) return null;
  const items = proof.unproven ?? [];
  const total = proof.unproven_count ?? items.length;
  return (
    <section aria-label={t("proof.title")} className="space-y-1 rounded-md border border-border bg-surface p-3 text-xs">
      <h4 className="flex items-center gap-1 text-sm font-medium">
        {t("proof.title")}
        <InfoTip text={t("proof.info")} label={t("proof.title")} />
      </h4>
      {proof.failed ? (
        <p className="text-warning">{t("proof.failed")}</p>
      ) : (
        <>
          {!!proof.confirmed && <p className="text-success">{t("proof.confirmed", { count: proof.confirmed })}</p>}
          {total > 0 && (
            <>
              <p className="text-warning">{t("proof.unproven", { count: total })}</p>
              <ul className="space-y-0.5 pl-3">
                {items.map((x) => (
                  <li key={`${x.text}|${x.reason}`} className="break-words">
                    <span className="font-medium">{x.text}</span> <span className="text-muted">({t(`proof.reason.${x.reason}`)})</span>
                  </li>
                ))}
                {total > items.length && <li className="text-muted">{t("proof.more", { count: total - items.length })}</li>}
              </ul>
            </>
          )}
          {!!proof.unchecked && <p className="text-muted">{t("proof.unchecked", { count: proof.unchecked })}</p>}
          {proof.fix && proof.fix !== "none" && (
            <p className="text-muted">
              {t(`proof.fix.${proof.fix}`)} {proof.fix_error}
            </p>
          )}
        </>
      )}
    </section>
  );
}
