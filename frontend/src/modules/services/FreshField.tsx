// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useId, useState } from "react";
import { InfoTip, InputField } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { TraceCounter } from "./servicesApi";

/** Ważność odczytu operacji i licznik odczytów obsłużonych wcześniejszym wynikiem. Pusta wartość = wyłączone. */
export function FreshField({ value, onChange, serviceId, operation }: { value: string; onChange: (value: string) => void; serviceId: string; operation: string | null }) {
  const t = useT();
  const labelId = useId();
  const [counter, setCounter] = useState<TraceCounter | null>(null);
  useEffect(() => {
    if (!operation) return;
    let alive = true;
    // licznik jest dodatkiem: bez niego formularz działa tak samo
    api<{ items: TraceCounter[] }>(`/services/${serviceId}/traces`).then(
      (r) => alive && setCounter(r.items.find((c) => c.operation === operation) ?? null),
      () => undefined,
    );
    return () => {
      alive = false;
    };
  }, [serviceId, operation]);
  return (
    <div className="space-y-1.5" role="group" aria-labelledby={labelId}>
      <span id={labelId} className="flex items-center gap-1 text-sm font-medium">
        {t("traces.fresh")}
        <InfoTip text={t("traces.fresh.info")} label={`${t("info.more")}: ${t("traces.fresh")}`} />
      </span>
      <InputField type="number" min={0} max={3600} step={1} label={t("traces.fresh.seconds")} value={value} onChange={onChange} placeholder={t("traces.fresh.off")} />
      {counter && <p className="text-xs text-muted">{t("traces.counter", { hits: counter.hits, total: counter.hits + counter.reads })}</p>}
    </div>
  );
}
