// SPDX-License-Identifier: LicenseRef-ABPM
/** Jak przypiąć tablet (iPad: Dostęp nadzorowany, Android: przypinanie aplikacji), w ikonie (i). */
import { InfoTip } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

export function KioskHelp() {
  const t = useT();
  return (
    <span className="inline-flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
      {(["ipad", "android"] as const).map((device) => (
        <span key={device} className="inline-flex items-center gap-1">
          {t(`kiosk.help.${device}`)}
          <InfoTip text={t(`kiosk.help.${device}_how`)} label={t(`kiosk.help.${device}`)} />
        </span>
      ))}
    </span>
  );
}
