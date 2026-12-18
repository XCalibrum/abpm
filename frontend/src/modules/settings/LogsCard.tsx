// SPDX-License-Identifier: LicenseRef-ABPM
import { ScrollText } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, Segmented } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Row {
  time: string;
  level: string;
  logger: string;
  message: string;
}
type Level = "WARNING" | "ERROR" | "INFO";

/** Ostatnie wiersze dziennika serwera: żeby błąd u klienta dało się zrozumieć bez dostępu do maszyny. */
export function LogsCard() {
  const t = useT();
  const [level, setLevel] = useState<Level>("WARNING");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      const r = await api<{ items: Row[] }>(`/logs?level=${level}&limit=200`);
      setRows([...r.items].reverse());
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [level]);
  useEffect(() => {
    void load();
  }, [load]);

  return (
    <Card title={t("settings.logs")} icon={ScrollText} collapseKey="settings-logs" actions={<Button variant="ghost" onClick={() => void load()}>{t("settings.logs.refresh")}</Button>}>
      <Segmented<Level>
        label={t("settings.logs")}
        value={level}
        onChange={setLevel}
        options={[
          { value: "ERROR", label: t("settings.logs.error") },
          { value: "WARNING", label: t("settings.logs.warning") },
          { value: "INFO", label: t("settings.logs.all") },
        ]}
      />
      {error && <Alert>{error}</Alert>}
      {rows && rows.length === 0 && <p className="mt-2 text-sm text-muted">{t("settings.logs.empty")}</p>}
      {rows && rows.length > 0 && (
        <ul className="mt-2 max-h-96 space-y-1 overflow-y-auto overflow-x-hidden font-mono text-xs">
          {rows.map((r, i) => (
            <li key={i} className={r.level === "ERROR" || r.level === "CRITICAL" ? "text-danger" : r.level === "WARNING" ? "text-warning" : "text-muted"}>
              <span className="text-muted">{r.time.replace("T", " ").slice(0, 19)}</span> {r.level} {r.logger}: <span className="break-words text-text">{r.message}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
