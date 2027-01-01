// SPDX-License-Identifier: LicenseRef-ABPM
import { Play } from "lucide-react";
import { useState } from "react";
import { Button, Card, ProgressIndicator, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** Próba kodu na przykładowych danych, bez uruchamiania procesu. Dane nie są zapisywane w kroku. */
export function ScriptTry({ script, inputs }: { script: string; inputs: string[] }) {
  const t = useT();
  const [typed, setTyped] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [out, setOut] = useState<{ result?: string; error?: string }>({});
  const data = typed ?? JSON.stringify(Object.fromEntries(inputs.map((n) => [n, ""])), null, 2);

  const run = async () => {
    let parsed: unknown;
    try {
      parsed = JSON.parse(data);
    } catch {
      parsed = null;
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      setOut({ error: t("script.bad_json") });
      return;
    }
    setRunning(true);
    setOut({});
    try {
      const r = await api<{ result: unknown }>("/processes/script/run", { method: "POST", body: { script, data: parsed } });
      setOut({ result: JSON.stringify(r.result, null, 2) });
    } catch (err) {
      setOut({ error: humanMessage(err) });
    } finally {
      setRunning(false);
    }
  };

  return (
    <Card title={t("script.try")} collapseKey="process.script.try">
      <TextArea mono label={t("script.try_data")} value={data} onChange={setTyped} rows={5} />
      <Button variant="secondary" busy={running} onClick={() => void run()}>
        <Play size={14} aria-hidden />
        {t("script.run")}
      </Button>
      <ProgressIndicator active={running} step={t("script.running")} />
      {out.error && (
        <p role="alert" className="whitespace-pre-wrap text-xs text-danger">
          {out.error}
        </p>
      )}
      {out.result !== undefined && (
        <figure className="space-y-1">
          <figcaption className="text-sm text-muted">{t("script.result")}</figcaption>
          <pre className="max-h-64 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words rounded-md border border-border bg-raised p-2 font-mono text-xs">{out.result}</pre>
        </figure>
      )}
    </Card>
  );
}
