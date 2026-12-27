// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { Alert, ErrorBoundary, ProgressIndicator } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { Addon } from "./api";
import { loadAddon, type AddonModule } from "./sdk";

/** Ładuje interfejs dodatku i pokazuje jego część (`Page` albo `Settings`). */
export function AddonSlot({ addon, part }: { addon: Addon; part: keyof AddonModule }) {
  const t = useT();
  const [module, setModule] = useState<AddonModule | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let current = true;
    setModule(null);
    setFailed(false);
    loadAddon(addon.web).then(
      (m) => current && setModule(m),
      () => current && setFailed(true),
    );
    return () => void (current = false);
  }, [addon.web]);
  if (failed) return <Alert>{t("addons.load_failed", { name: addon.name })}</Alert>;
  const Part = module?.[part];
  return Part ? (
    <ErrorBoundary>
      <Part />
    </ErrorBoundary>
  ) : (
    <ProgressIndicator active={!module} />
  );
}
