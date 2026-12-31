// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, Card, TextField } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

/** Najczęstsze nagłówki żądań (MDN), bez tych, które ustawia poświadczenie albo samo połączenie. */
const COMMON_HEADERS = ["Accept", "Accept-Charset", "Accept-Encoding", "Accept-Language", "Cache-Control", "Content-Language", "Content-Type", "Date", "Expect", "From", "If-Match", "If-Modified-Since", "If-None-Match", "If-Unmodified-Since", "Origin", "Pragma", "Prefer", "Range", "Referer", "User-Agent", "X-Api-Key", "X-Api-Version", "X-Correlation-ID", "X-Request-ID", "X-Requested-With"];

type Row = [name: string, value: string];

const toHeaders = (rows: Row[]) => Object.fromEntries(rows.filter(([name]) => name.trim()).map(([name, value]) => [name.trim(), value]));

/** Stałe nagłówki żądania jako lista z dodawaniem i usuwaniem. Wiersz bez nazwy nie jest zapisywany. */
export function HeadersField({ value, onChange, collapseKey, error }: { value: Record<string, string>; onChange: (next: Record<string, string>) => void; collapseKey: string; error?: string | null }) {
  const t = useT();
  const saved = JSON.stringify(value);
  const [rows, setRows] = useState<Row[]>(() => Object.entries(value));
  useEffect(() => {
    setRows((current) => (JSON.stringify(toHeaders(current)) === saved ? current : Object.entries(JSON.parse(saved) as Record<string, string>)));
  }, [saved]);

  const change = (next: Row[]) => {
    setRows(next);
    const headers = toHeaders(next);
    if (JSON.stringify(headers) !== saved) onChange(headers);
  };
  const update = (index: number, row: Row) => change(rows.map((old, i) => (i === index ? row : old)));

  return (
    <Card
      title={t("svc.headers")}
      collapseKey={collapseKey}
      summary={Object.keys(value).join(", ")}
      className="bg-bg"
      invalid={error ? [error] : undefined}
      actions={
        <Button variant="ghost" onClick={() => setRows([...rows, ["", ""]])}>
          <Plus size={14} aria-hidden />
          {t("svc.headers.add")}
        </Button>
      }
    >
      <p className="text-xs text-muted">{t("svc.headers.hint")}</p>
      {rows.map(([name, text], index) => (
        <div key={index} className="grid grid-cols-[1fr_2fr_auto] items-end gap-3">
          <TextField label={t("svc.headers.name")} value={name} suggestions={COMMON_HEADERS} onCommit={(next) => update(index, [next, text])} />
          <TextField label={t("svc.headers.value")} value={text} onCommit={(next) => update(index, [name, next])} />
          <Button variant="ghost" aria-label={t("svc.headers.remove", { name: name || String(index + 1) })} onClick={() => change(rows.filter((_, i) => i !== index))}>
            <Trash2 size={14} aria-hidden />
          </Button>
        </div>
      ))}
    </Card>
  );
}
