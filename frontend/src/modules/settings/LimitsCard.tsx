// SPDX-License-Identifier: LicenseRef-ABPM
import { Gauge, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  ChoiceField,
  PERSON_SOURCE,
  PickerChoiceField,
  Segmented,
  Switch,
  TextField,
} from "@/modules/design_system";
import { LimitBar } from "@/modules/runs";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { KEYS, type SettingItem } from "./api";

interface Limit {
  id: string;
  scope: "user" | "system";
  user_id: string | null;
  user_name: string | null;
  runtime: string | null;
  period: "day" | "month";
  max_tokens: number;
  used: number | null;
}
type Kind = "default" | "user" | "system";

const RUNTIMES = [
  "claude-cli",
  "copilot-cli",
  "cursor-cli",
  "openai-compatible",
];
const fmt = (n: number) => n.toLocaleString("pl-PL");

/** Limity tokenów: administrator ustawia, każdy widzi własne zużycie. Wyłącznik globalny w ustawieniu runtime.limits_enabled. */
export function LimitsCard({
  items,
  save,
}: {
  items: Record<string, SettingItem>;
  save: (key: string, value: unknown) => Promise<boolean>;
}) {
  const t = useT();
  const enabled = items[KEYS.limitsEnabled]?.value !== false;
  const [rows, setRows] = useState<Limit[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState<Kind>("default");
  const [userId, setUserId] = useState<string | null>(null);
  const [runtime, setRuntime] = useState("");
  const [period, setPeriod] = useState<"day" | "month">("day");
  const [max, setMax] = useState("");

  const load = useCallback(async () => {
    try {
      setRows((await api<{ items: Limit[] }>("/limits")).items);
    } catch (e) {
      setError(humanMessage(e));
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const add = async () => {
    const n = Number(max.replace(/\s/g, ""));
    if (!Number.isInteger(n) || n < 1) return setError(t("limits.bad_number"));
    if (kind === "user" && !userId) return setError(t("limits.user_pick"));
    setError(null);
    try {
      await api("/limits", {
        method: "PUT",
        body: {
          scope: kind === "system" ? "system" : "user",
          user_id: kind === "user" ? userId : null,
          runtime: runtime || null,
          period,
          max_tokens: n,
        },
      });
      setMax("");
      await load();
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const remove = async (id: string) => {
    try {
      await api(`/limits/${id}`, { method: "DELETE" });
      await load();
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const rtName = (r: string | null) => r ?? t("limits.runtime.all");
  const who = (r: Limit) =>
    r.scope === "system"
      ? t("limits.who.system")
      : (r.user_name ?? t("limits.who.default"));

  return (
    <Card
      title={t("limits.title")}
      icon={Gauge}
      info={t("limits.info")}
      collapseKey="settings-limits"
    >
      <Switch
        checked={enabled}
        onChange={(v) => void save(KEYS.limitsEnabled, v)}
        label={t("limits.enabled")}
      />
      {!enabled && <p className="text-sm text-muted">{t("limits.off")}</p>}
      {error && <Alert>{error}</Alert>}
      {rows.length === 0 && (
        <p className="text-sm text-muted">{t("limits.none")}</p>
      )}
      <ul className="space-y-3">
        {rows.map((r) => (
          <li key={r.id} className="space-y-1" data-testid="limit-row">
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span>
                <strong>{who(r)}</strong> · {rtName(r.runtime)} ·{" "}
                {t(`limits.period.${r.period}`)}
              </span>
              <Button
                variant="ghost"
                aria-label={t("limits.delete", { name: who(r) })}
                onClick={() => void remove(r.id)}
              >
                <Trash2 size={14} aria-hidden />
              </Button>
            </div>
            {r.used === null ? (
              <p className="text-xs text-muted">{fmt(r.max_tokens)}</p>
            ) : (
              <>
                <LimitBar used={r.used} max={r.max_tokens} />
                <p className="text-xs text-muted">
                  {t("limits.used", {
                    used: fmt(r.used),
                    max: fmt(r.max_tokens),
                  })}
                </p>
              </>
            )}
          </li>
        ))}
      </ul>
      <div className="space-y-3 border-t border-border pt-3">
        <Segmented<Kind>
          label={t("limits.add")}
          value={kind}
          onChange={setKind}
          options={[
            { value: "default", label: t("limits.scope.default") },
            { value: "user", label: t("limits.scope.user") },
            { value: "system", label: t("limits.scope.system") },
          ]}
        />
        {kind === "user" && (
          <PickerChoiceField
            label={t("limits.user")}
            source={PERSON_SOURCE}
            value={userId}
            onChange={setUserId}
            modalOnly
          />
        )}
        <ChoiceField
          label={t("limits.runtime")}
          value={runtime}
          onChange={setRuntime}
          choices={[
            { value: "", label: t("limits.runtime.all") },
            ...RUNTIMES.map((r) => ({ value: r, label: r })),
          ]}
        />
        <Segmented<"day" | "month">
          label={t("limits.period")}
          value={period}
          onChange={setPeriod}
          options={[
            { value: "day", label: t("limits.period.day") },
            { value: "month", label: t("limits.period.month") },
          ]}
        />
        <TextField
          label={t("limits.max")}
          value={max}
          onCommit={setMax}
          placeholder="1000000"
        />
        <Button variant="primary" onClick={() => void add()}>
          {t("limits.add")}
        </Button>
      </div>
    </Card>
  );
}
