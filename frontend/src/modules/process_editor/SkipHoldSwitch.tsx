// SPDX-License-Identifier: LicenseRef-ABPM
import { InfoTip, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

/** Wyjątek kroku od poczekalni: jego wywołania wychodzą od razu. */
export function SkipHoldSwitch({ checked, onChange }: { checked: boolean; onChange: (on: boolean) => void }) {
  const t = useT();
  return (
    <div className="flex items-center gap-1 pt-1">
      <Switch checked={checked} onChange={onChange} label={t("effects.hold.skip")} />
      <InfoTip text={t("effects.hold.skip.info")} label={`${t("info.more")}: ${t("effects.hold.skip")}`} />
    </div>
  );
}
