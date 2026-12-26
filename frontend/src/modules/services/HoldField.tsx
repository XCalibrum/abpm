// SPDX-License-Identifier: LicenseRef-ABPM
import { InfoTip, InputField } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { useId } from "react";
import type { EffectClass } from "./servicesApi";

/** Wartość do zapisu: poczekalnia działa tylko dla nieodwracalnego zapisu. */
export const holdMinutes = (value: string, effectClass: EffectClass, readOnly = false): number => (!readOnly && effectClass === "irreversible" ? Number(value) || 0 : 0);

/** Ile minut operacja nieodwracalna czeka, zanim wyjdzie. Pusta wartość = wyłączone. */
export function HoldField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const t = useT();
  const labelId = useId();
  return (
    <div className="space-y-1.5" role="group" aria-labelledby={labelId}>
      <span id={labelId} className="flex items-center gap-1 text-sm font-medium">
        {t("effects.hold")}
        <InfoTip text={t("effects.hold.info")} label={`${t("info.more")}: ${t("effects.hold")}`} />
      </span>
      <InputField type="number" min={0} max={1440} step={1} label={t("effects.hold.minutes")} value={value} onChange={onChange} placeholder={t("effects.hold.off")} />
    </div>
  );
}
