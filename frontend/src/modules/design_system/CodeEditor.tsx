// SPDX-License-Identifier: LicenseRef-ABPM
import { CircleCheck, CircleX, TriangleAlert } from "lucide-react";
import { useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { CodeEdit, CodeProblem, CodeSuggestions, CodeToken } from "./codeText";
import { useReadOnly } from "./readOnly";

const COLORS: Record<CodeToken["kind"], string> = { keyword: "text-accent", string: "text-success", comment: "italic text-muted", number: "text-warning", param: "font-semibold text-accent", plain: "" };
/** te same metryki pod spodem (kolory) i na wierzchu (pole), inaczej kursor rozjedzie się z tekstem */
const LAYER = "m-0 whitespace-pre-wrap px-2 font-mono text-xs leading-5 [overflow-wrap:anywhere] [tab-size:4]";

export interface CodeEditorProps {
  label: string;
  value: string;
  onChange: (next: string) => void;
  /** kolory: linie pocięte na kawałki */
  highlight: (code: string) => CodeToken[][];
  /** podpowiedzi przy kursorze (`forced` = Ctrl+spacja) */
  suggest: (code: string, caret: number, forced: boolean) => CodeSuggestions;
  indent: (code: string, from: number, to: number, out: boolean) => CodeEdit;
  newline: (code: string, from: number, to: number) => CodeEdit;
  /** wynik sprawdzenia (`null` = jeszcze nie sprawdzono), `code` mówi, której treści dotyczy */
  checked: { code: string; problems: CodeProblem[] } | null;
  /** napis, gdy nie ma błędów */
  okText: ReactNode;
}

/** Edytor kodu: numery linii, kolory, podpowiedzi i lista błędów, z której przechodzi się do miejsca. Długa linia się
 *  zawija. Język podają funkcje z właściwości, a sprawdzanie robi ten, kto go używa. */
export function CodeEditor({ label, value, onChange, highlight, suggest, indent, newline, checked, okText }: CodeEditorProps) {
  const t = useT();
  const readOnly = useReadOnly();
  const area = useRef<HTMLTextAreaElement>(null);
  const caret = useRef<number | null>(null);
  const [menu, setMenu] = useState<(CodeSuggestions & { index: number }) | null>(null);
  const [leaving, setLeaving] = useState(false);

  useLayoutEffect(() => {
    if (caret.current === null) return;
    area.current?.setSelectionRange(caret.current, caret.current);
    caret.current = null;
  }, [value]);

  const apply = ({ from, to, insert }: CodeEdit) => {
    const el = area.current!;
    el.focus();
    el.setSelectionRange(from, to);
    // execCommand zachowuje cofanie (Ctrl+Z); gdzie go nie ma, podmieniamy wartość sami
    if (document.execCommand?.("insertText", false, insert)) return;
    caret.current = from + insert.length;
    onChange(value.slice(0, from) + insert + value.slice(to));
  };

  const open = (code: string, at: number, forced = false) => {
    const next = suggest(code, at, forced);
    setMenu(next.items.length ? { ...next, index: 0 } : null);
  };

  const pick = (item: string) => {
    apply({ from: menu!.from, to: area.current!.selectionStart, insert: item });
    setMenu(null);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (readOnly) return;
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

  const jump = (p: CodeProblem) => {
    if (!p.line) return area.current?.focus();
    const lines = value.split("\n");
    const start = lines.slice(0, p.line - 1).join("\n").length + (p.line > 1 ? 1 : 0);
    const from = start + Math.max(0, (p.column ?? 1) - 1);
    area.current?.focus();
    area.current?.setSelectionRange(from, p.end_column ? start + p.end_column - 1 : p.column ? from : start + (lines[p.line - 1]?.length ?? 0));
  };

  const lines = highlight(value);
  const problems = checked?.problems ?? [];
  const marked = new Map(checked?.code === value ? [...problems].reverse().map((p) => [p.line, p.severity ?? "error"]) : []);
  const numbers = `${Math.max(2, String(lines.length).length) + 2}ch`;

  return (
    <div className="space-y-2">
      <div className="max-h-[32rem] overflow-y-auto overflow-x-hidden rounded-md border border-field bg-surface">
        <div className="relative min-h-24 py-1.5">
          <div aria-hidden>
            {lines.map((tokens, i) => (
              <div key={i} className="flex">
                <span style={{ width: numbers }} className={cn("shrink-0 select-none border-r border-border pr-2 text-right font-mono text-xs leading-5 text-muted", marked.get(i + 1) === "error" && "bg-danger/20 text-danger", marked.get(i + 1) === "warning" && "bg-warning/20 text-warning")}>
                  {i + 1}
                </span>
                <span className={cn(LAYER, "min-h-5 min-w-0 flex-1 text-text", marked.get(i + 1) === "error" && "bg-danger/10", marked.get(i + 1) === "warning" && "bg-warning/10")}>
                  {tokens.map((token, n) => (
                    <span key={n} className={COLORS[token.kind]}>
                      {token.text}
                    </span>
                  ))}
                </span>
              </div>
            ))}
          </div>
          <textarea
            ref={area}
            aria-label={label}
            value={value}
            readOnly={readOnly}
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
            style={{ left: numbers, width: `calc(100% - ${numbers})` }}
            className={cn(LAYER, "absolute inset-y-0 resize-none overflow-hidden bg-transparent py-1.5 text-transparent caret-text")}
          />
        </div>
      </div>
      {menu && (
        <ul role="listbox" aria-label={t("script.suggestions")} className="flex max-h-32 flex-wrap gap-1 overflow-y-auto overflow-x-hidden">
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
          <p className="flex flex-wrap items-center gap-1 text-success">
            <CircleCheck size={14} aria-hidden />
            {okText}
          </p>
        )}
        {problems.map((p, i) => (
          <button key={i} type="button" onClick={() => jump(p)} className={cn("flex w-full items-start gap-1 text-left hover:underline", p.severity === "warning" ? "text-warning" : "text-danger")}>
            {p.severity === "warning" ? <TriangleAlert size={14} className="shrink-0" aria-hidden /> : <CircleX size={14} className="shrink-0" aria-hidden />}
            {p.line ? t("script.problem", { line: p.line, message: p.message }) : p.message}
          </button>
        ))}
      </div>
    </div>
  );
}
