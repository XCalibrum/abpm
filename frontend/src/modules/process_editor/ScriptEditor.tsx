// SPDX-License-Identifier: LicenseRef-ABPM
import { CircleCheck, CircleX, TriangleAlert, WandSparkles } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { Button, Card, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { highlight, indent, newline, suggest, type Edit, type Suggestions, type Token } from "./scriptText";

export interface Problem {
  line: number;
  column: number;
  end_column: number;
  severity: "error" | "warning";
  message: string;
}

const COLORS: Record<Token["kind"], string> = { keyword: "text-accent", string: "text-success", comment: "italic text-muted", number: "text-warning", plain: "" };
/** te same metryki pod spodem (kolory) i na wierzchu (pole), inaczej kursor rozjedzie się z tekstem */
const LAYER = "col-start-1 row-start-1 m-0 whitespace-pre px-2 py-1.5 font-mono text-xs leading-5";
const CHECK_DELAY = 500;

/** Edytor kodu Starlark: numery linii, kolory, podpowiedzi, sprawdzanie w locie i formatowanie. */
export function ScriptEditor({ value, onChange, inputs }: { value: string; onChange: (next: string) => void; inputs: string[] }) {
  const t = useT();
  const area = useRef<HTMLTextAreaElement>(null);
  const caret = useRef<number | null>(null);
  const [menu, setMenu] = useState<(Suggestions & { index: number }) | null>(null);
  const [leaving, setLeaving] = useState(false);
  const [checked, setChecked] = useState<{ code: string; problems: Problem[] } | null>(null);
  const [formatting, setFormatting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const abort = new AbortController();
    const timer = setTimeout(() => {
      api<{ problems: Problem[] }>("/processes/script/check", { method: "POST", body: { script: value }, signal: abort.signal })
        .then((r) => setChecked({ code: value, problems: r.problems }))
        .catch(() => setChecked(null)); // bez sprawdzania da się pisać dalej, błąd pokaże publikacja
    }, CHECK_DELAY);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [value]);

  useLayoutEffect(() => {
    if (caret.current === null) return;
    area.current?.setSelectionRange(caret.current, caret.current);
    caret.current = null;
  }, [value]);

  const apply = ({ from, to, insert }: Edit) => {
    const el = area.current!;
    el.focus();
    el.setSelectionRange(from, to);
    // execCommand zachowuje cofanie (Ctrl+Z); gdzie go nie ma, podmieniamy wartość sami
    if (document.execCommand?.("insertText", false, insert)) return;
    caret.current = from + insert.length;
    onChange(value.slice(0, from) + insert + value.slice(to));
  };

  const open = (code: string, at: number, forced = false) => {
    const next = suggest(code, at, inputs, forced);
    setMenu(next.items.length ? { ...next, index: 0 } : null);
  };

  const pick = (item: string) => {
    apply({ from: menu!.from, to: area.current!.selectionStart, insert: item });
    setMenu(null);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    const { selectionStart: from, selectionEnd: to } = e.currentTarget;
    if (e.ctrlKey && e.code === "Space") {
      e.preventDefault();
      open(value, from, true);
      return;
    }
    if (menu && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      setMenu({ ...menu, index: (menu.index + step + menu.items.length) % menu.items.length });
      return;
    }
    if (menu && (e.key === "Enter" || e.key === "Tab")) {
      e.preventDefault();
      pick(menu.items[menu.index]!);
      return;
    }
    if (e.key === "Escape") {
      // pierwsze Esc zamyka podpowiedzi, a następny Tab wychodzi z pola
      e.stopPropagation();
      setMenu(null);
      setLeaving(true);
      return;
    }
    if (e.key === "Tab" && !leaving) {
      e.preventDefault();
      apply(indent(value, from, to, e.shiftKey));
    } else if (e.key === "Enter" && !e.ctrlKey) {
      e.preventDefault();
      apply(newline(value, from, to));
    }
    if (e.key !== "Shift") setLeaving(false);
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) setMenu(null);
  };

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

  const jump = (p: Problem) => {
    const start = value.split("\n").slice(0, p.line - 1).join("\n").length + (p.line > 1 ? 1 : 0);
    area.current?.focus();
    area.current?.setSelectionRange(start + p.column - 1, start + p.end_column - 1);
  };

  const lines = highlight(value);
  const problems = checked?.problems ?? [];
  const marked = new Map(checked?.code === value ? [...problems].reverse().map((p) => [p.line, p.severity]) : []);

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
      <div className="flex max-h-[32rem] overflow-auto rounded-md border border-field bg-surface">
        <div aria-hidden className="sticky left-0 z-10 h-max min-h-full shrink-0 select-none border-r border-border bg-raised py-1.5 text-right font-mono text-xs leading-5 text-muted">
          {lines.map((_, i) => (
            <div key={i} className={cn("px-2", marked.get(i + 1) === "error" && "bg-danger/20 text-danger", marked.get(i + 1) === "warning" && "bg-warning/20 text-warning")}>
              {i + 1}
            </div>
          ))}
        </div>
        <div className="grid min-w-max flex-1 auto-rows-max">
          <pre aria-hidden className={cn(LAYER, "text-text")}>
            {lines.map((tokens, i) => (
              <div key={i} className={cn("h-5", marked.get(i + 1) === "error" && "bg-danger/10", marked.get(i + 1) === "warning" && "bg-warning/10")}>
                {tokens.map((token, n) => (
                  <span key={n} className={COLORS[token.kind]}>
                    {token.text}
                  </span>
                ))}
              </div>
            ))}
          </pre>
          <textarea
            ref={area}
            aria-label={t("script.code")}
            value={value}
            wrap="off"
            spellCheck={false}
            autoCapitalize="off"
            autoComplete="off"
            autoCorrect="off"
            onChange={(e) => {
              onChange(e.target.value);
              open(e.target.value, e.target.selectionStart);
            }}
            onKeyDown={onKeyDown}
            onClick={() => setMenu(null)}
            onBlur={() => setMenu(null)}
            className={cn(LAYER, "h-full w-full resize-none overflow-hidden bg-transparent text-transparent caret-text")}
          />
        </div>
      </div>
      {menu && (
        <ul role="listbox" aria-label={t("script.suggestions")} className="flex max-h-32 flex-wrap gap-1 overflow-auto">
          {menu.items.map((item, i) => (
            <li key={item} role="option" aria-selected={i === menu.index}>
              <button
                type="button"
                tabIndex={-1}
                // mousedown, a nie click: pole nie może stracić fokusu przed wstawieniem
                onMouseDown={(e) => {
                  e.preventDefault();
                  pick(item);
                }}
                className={cn("rounded border px-2 py-0.5 font-mono text-xs", i === menu.index ? "border-accent bg-accent/15 text-text" : "border-border bg-raised text-muted hover:text-text")}
              >
                {item}
              </button>
            </li>
          ))}
        </ul>
      )}
      <div aria-live="polite" className="space-y-1 text-xs">
        {checked && !problems.length && (
          <p className="flex items-center gap-1 text-success">
            <CircleCheck size={14} aria-hidden />
            {t("script.ok")}
          </p>
        )}
        {problems.map((p, i) => (
          <button key={i} type="button" onClick={() => jump(p)} className={cn("flex w-full items-start gap-1 text-left hover:underline", p.severity === "error" ? "text-danger" : "text-warning")}>
            {p.severity === "error" ? <CircleX size={14} className="shrink-0" aria-hidden /> : <TriangleAlert size={14} className="shrink-0" aria-hidden />}
            {t("script.problem", { line: p.line, message: p.message })}
          </button>
        ))}
        {error && <p className="text-danger">{error}</p>}
      </div>
      <ProgressIndicator active={formatting} step={t("script.formatting")} />
    </Card>
  );
}
