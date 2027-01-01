// SPDX-License-Identifier: LicenseRef-ABPM
import { Table2, WandSparkles } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, Button, Card, CodeEditor, Editing } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { Connector, QueryCheck } from "./connectors";
import { highlightQuery, indentQuery, newlineQuery, suggestQuery } from "./queryText";
import { describeResource, ResourceDialog } from "./ResourcePicker";

const CHECK_DELAY = 400;

/** Edytor zapytania w języku systemu: kolory, podpowiedzi, sprawdzanie w locie przez łącznik, formatowanie i wybór tabeli.
 *  `onChecked` dostaje wynik sprawdzenia aktualnej treści (parametry, czy tylko czyta), `null` w trakcie pisania. */
export function QueryEditor({ serviceId, connector, value, onChange, onChecked, environment }: { serviceId: string; connector: Connector; value: string; onChange: (next: string) => void; onChecked?: (found: QueryCheck | null) => void; environment?: string }) {
  const t = useT();
  const [checked, setChecked] = useState<{ code: string; found: QueryCheck } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [words, setWords] = useState<string[]>([]);
  const [picking, setPicking] = useState(false);
  const report = useRef(onChecked);
  report.current = onChecked;
  const current = useRef(value);
  current.current = value;

  useEffect(() => {
    report.current?.(null);
    if (!value.trim()) {
      setChecked(null);
      return;
    }
    const abort = new AbortController();
    const timer = setTimeout(() => {
      api<QueryCheck>(`/services/connectors/${encodeURIComponent(connector.id)}/check`, { method: "POST", body: { text: value }, signal: abort.signal }).then(
        (found) => {
          setFailed(null);
          setChecked({ code: value, found });
          report.current?.(found);
        },
        (e: unknown) => {
          if ((e as Error).name !== "AbortError") setFailed(humanMessage(e));
        },
      );
    }, CHECK_DELAY);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [value, connector.id]);

  const learn = useCallback((more: string[]) => setWords((old) => [...new Set([...old, ...more])]), []);

  const insert = async (name: string) => {
    setPicking(false);
    learn([name]);
    const text = current.current;
    onChange(text ? `${text}${/\s$/.test(text) ? "" : " "}${name}` : name);
    // nazwy kolumn trafiają do podpowiedzi, brak dostępu do nich nie przeszkadza w pisaniu
    await describeResource(serviceId, name, environment).then((d) => learn(d.columns.map((c) => c.name)), () => undefined);
  };

  const fresh = checked?.code === value ? checked.found : null;
  return (
    <Card
      title={t("svc.query.text")}
      info={t(`svc.query.hint.${connector.language}`, { example: connector.example })}
      collapseKey="service.query.text"
      actions={
        <Editing>
          <Button variant="ghost" onClick={() => setPicking(true)}>
            <Table2 size={14} aria-hidden />
            {t("svc.query.tables")}
          </Button>
          <Button variant="ghost" disabled={!fresh?.ok || fresh.formatted === value} onClick={() => onChange(fresh!.formatted)}>
            <WandSparkles size={14} aria-hidden />
            {t("script.format")}
          </Button>
        </Editing>
      }
    >
      <CodeEditor
        label={t("svc.query.text")}
        value={value}
        onChange={onChange}
        highlight={(code) => highlightQuery(code, connector.language)}
        suggest={(code, at, forced) => suggestQuery(code, at, connector.language, [...connector.keywords, ...words], forced)}
        indent={indentQuery}
        newline={newlineQuery}
        checked={checked ? { code: checked.code, problems: checked.found.problems } : null}
        okText={checked?.found.read_only ? t("svc.query.ok_read") : t("svc.query.ok_write")}
      />
      {failed && <Alert>{failed}</Alert>}
      <ResourceDialog open={picking} onOpenChange={setPicking} serviceId={serviceId} environment={environment} value={null} onPick={(name) => void insert(name)} />
    </Card>
  );
}
