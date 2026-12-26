// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useRef } from "react";
import { Alert, Button } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

/** Konflikt zapisu albo nowsza wersja przy niezapisanych zmianach: wybór, nigdy ciche nadpisanie. */
export function SyncNotice({ conflict, stale, onLoad, onOverwrite }: { conflict: boolean; stale: boolean; onLoad: () => void; onOverwrite: () => void }) {
  const t = useT();
  const ref = useRef<HTMLDivElement>(null);
  // przycisk „Zapisz” bywa daleko od początku strony, więc wybór sam pokazuje się na ekranie
  useEffect(() => {
    if (conflict) ref.current?.scrollIntoView?.({ block: "nearest" });
  }, [conflict]);
  if (!conflict && !stale) return null;
  return (
    <div ref={ref}>
      <Alert>
        <span className="flex flex-wrap items-center gap-2">
          <span>{t(conflict ? "sync.conflict" : "sync.stale")}</span>
          <Button onClick={onLoad}>{t("sync.load")}</Button>
          {conflict && <Button onClick={onOverwrite}>{t("sync.overwrite")}</Button>}
        </span>
      </Alert>
    </div>
  );
}
