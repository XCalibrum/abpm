// SPDX-License-Identifier: LicenseRef-ABPM
import { Gauge } from "lucide-react";
import { useEffect, useState } from "react";
import { Card } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Mine {
  id: string;
  runtime: string | null;
  period: "day" | "month";
  max_tokens: number;
  used: number;
  inherited: boolean;
}

const fmt = (n: number) => n.toLocaleString("pl-PL");

/** Pasek zużycia limitu: ostrzega od 80 %, czerwony po wyczerpaniu. */
export function LimitBar({ used, max }: { used: number; max: number }) {
  const pct = Math.min(100, Math.round((used / max) * 100));
  return (
    <div className="h-2 w-full overflow-hidden rounded bg-border" role="presentation">
      <div className={`h-full ${pct >= 100 ? "bg-danger" : pct >= 80 ? "bg-warning" : "bg-accent"}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

/** Limity tokenów obowiązujące zalogowaną osobę wraz ze zużyciem. Bez limitów albo przy wyłączniku karty nie ma. */
export function MyLimitsCard() {
  const t = useT();
  const [data, setData] = useState<{ enabled: boolean; items: Mine[] } | null>(null);
  useEffect(() => {
    api<{ enabled: boolean; items: Mine[] }>("/limits/me").then(setData, () => setData(null));
  }, []);
  if (!data || !data.enabled || data.items.length === 0) return null;
  return (
    <Card title={t("limits.mine")} icon={Gauge} collapseKey="me.limits" info={t("limits.info")}>
      <ul className="space-y-3">
        {data.items.map((r) => (
          <li key={r.id} className="space-y-1" data-testid="limit-row">
            <p className="text-sm">
              {r.runtime ?? t("limits.runtime.all")} · {t(`limits.period.${r.period}`)}
              {r.inherited && <span className="text-muted"> · {t("limits.inherited")}</span>}
            </p>
            <LimitBar used={r.used} max={r.max_tokens} />
            <p className="text-xs text-muted">
              {r.used >= r.max_tokens ? `${t("limits.exceeded")}. ` : ""}
              {t("limits.used", { used: fmt(r.used), max: fmt(r.max_tokens) })}
            </p>
          </li>
        ))}
      </ul>
    </Card>
  );
}
