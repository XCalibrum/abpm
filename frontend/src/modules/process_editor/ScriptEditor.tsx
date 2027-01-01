// SPDX-License-Identifier: LicenseRef-ABPM
import { WandSparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, Card, CodeEditor, ProgressIndicator, type CodeProblem } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { highlight, indent, newline, suggest } from "./scriptText";

const CHECK_DELAY = 500;

/** Edytor kodu Starlark: wspólny edytor ze sprawdzaniem w locie i formatowaniem. */
export function ScriptEditor({ value, onChange, inputs }: { value: string; onChange: (next: string) => void; inputs: string[] }) {
  const t = useT();
  const [checked, setChecked] = useState<{ code: string; problems: CodeProblem[] } | null>(null);
  const [formatting, setFormatting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const abort = new AbortController();
    const timer = setTimeout(() => {
      api<{ problems: CodeProblem[] }>("/processes/script/check", { method: "POST", body: { script: value }, signal: abort.signal })
        .then((r) => setChecked({ code: value, problems: r.problems }))
        .catch(() => setChecked(null)); // bez sprawdzania da się pisać dalej, błąd pokaże publikacja
    }, CHECK_DELAY);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [value]);

  const format = async () => {
    setFormatting(true);
    setError("");
    try {
      const r = await api<{ script: string }>("/processes/script/format", { method: "POST", body: { script: value } });
      if (r.script !== value) onChange(r.script);
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setFormatting(false);
    }
  };

  return (
    <Card
      title={t("script.code")}
      info={t("script.hint")}
      collapseKey="process.script.code"
      actions={
        <Button variant="ghost" busy={formatting} onClick={() => void format()}>
          <WandSparkles size={14} aria-hidden />
          {t("script.format")}
        </Button>
      }
    >
      <CodeEditor label={t("script.code")} value={value} onChange={onChange} highlight={highlight} suggest={(code, at, forced) => suggest(code, at, inputs, forced)} indent={indent} newline={newline} checked={checked} okText={t("script.ok")} />
      {error && <p className="text-xs text-danger">{error}</p>}
      <ProgressIndicator active={formatting} step={t("script.formatting")} />
    </Card>
  );
}
