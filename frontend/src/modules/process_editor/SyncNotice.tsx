// SPDX-License-Identifier: LicenseRef-ABPM
import { Alert, Button } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

/** Konflikt zapisu albo nowsza wersja przy niezapisanych zmianach: wybór, nigdy ciche nadpisanie. */
export function SyncNotice({ conflict, stale, onLoad, onOverwrite }: { conflict: boolean; stale: boolean; onLoad: () => void; onOverwrite: () => void }) {
  const t = useT();
  if (!conflict && !stale) return null;
  return (
    <Alert>
      <span className="flex flex-wrap items-center gap-2">
        <span>{t(conflict ? "process.sync.conflict" : "process.sync.stale")}</span>
        <Button onClick={onLoad}>{t("process.sync.load")}</Button>
        {conflict && <Button onClick={onOverwrite}>{t("process.sync.overwrite")}</Button>}
      </span>
    </Alert>
  );
}
