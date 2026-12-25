// SPDX-License-Identifier: LicenseRef-ABPM
import { ChoiceField, InfoTip } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { EFFECT_CLASSES, type EffectClass } from "./servicesApi";

/** Klasa skutku operacji zapisu (dziennik skutków przebiegu). */
export function EffectClassField({ value, onChange }: { value: EffectClass; onChange: (value: EffectClass) => void }) {
  const t = useT();
  return (
    <div className="space-y-1.5">
      <span className="flex items-center gap-1 text-sm font-medium">
        {t("effects.class")}
        <InfoTip text={t("effects.class.info")} label={`${t("info.more")}: ${t("effects.class")}`} />
      </span>
      <ChoiceField
        label={t("effects.class")}
        value={value}
        onChange={(next) => onChange(next as EffectClass)}
        choices={EFFECT_CLASSES.map((c) => ({ value: c, label: t(`effects.class.${c}`), detail: t(`effects.class.${c}.detail`) }))}
      />
    </div>
  );
}
