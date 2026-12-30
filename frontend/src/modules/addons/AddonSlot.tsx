// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState, type ComponentType, type ReactNode } from "react";
import { Alert, ErrorBoundary, ProgressIndicator } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { Addon } from "./api";
import { loadAddon, type AddonModule } from "./sdk";

/** Ładuje interfejs dodatku i pokazuje jego część. `fallback`: gdy dodatek tej części nie ma. */
export function AddonSlot<K extends keyof AddonModule>({ addon, part, props, fallback = null }: { addon: Addon; part: K; props?: AddonModule[K] extends ComponentType<infer P> | undefined ? P : never; fallback?: ReactNode }) {
  const t = useT();
  const [module, setModule] = useState<AddonModule | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let current = true;
    setModule(null);
    setFailed(false);
    if (!addon.web) return;
    loadAddon(addon.web).then(
      (m) => current && setModule(m),
      () => current && setFailed(true),
    );
    return () => void (current = false);
  }, [addon.web]);
  if (!addon.web) return fallback;
  if (failed) return <Alert>{t("addons.load_failed", { name: addon.name })}</Alert>;
  const Part = module?.[part] as ComponentType<object> | undefined;
  if (!module) return <ProgressIndicator active />;
  return Part ? (
    <ErrorBoundary>
      <Part {...((props ?? {}) as object)} />
    </ErrorBoundary>
  ) : (
    fallback
  );
}
