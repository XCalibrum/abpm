// SPDX-License-Identifier: LicenseRef-ABPM
import { InfoTip } from "./InfoTip";
import { AiAssist, type AiSuggestion } from "./AiAssist";
import { FieldTranslations } from "./FieldTranslations";
import { Markdown } from "@tiptap/markdown";
import { Placeholder } from "@tiptap/extensions";
import { EditorContent, useEditor, useEditorState, type Editor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import {
  Bold,
  Braces,
  Code,
  Heading2,
  Heading3,
  Italic,
  List,
  ListOrdered,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";

type Action = "section" | "subsection" | "bullets" | "numbers" | "bold" | "italic" | "code" | "code_block";

const ACTIONS: {
  key: Action;
  icon: LucideIcon;
  active: (e: Editor) => boolean;
  run: (e: Editor) => void;
}[] = [
  {
    key: "section",
    icon: Heading2,
    active: (e) => e.isActive("heading", { level: 2 }),
    run: (e) => e.chain().focus().toggleHeading({ level: 2 }).run(),
  },
  {
    key: "subsection",
    icon: Heading3,
    active: (e) => e.isActive("heading", { level: 3 }),
    run: (e) => e.chain().focus().toggleHeading({ level: 3 }).run(),
  },
  {
    key: "bullets",
    icon: List,
    active: (e) => e.isActive("bulletList"),
    run: (e) => e.chain().focus().toggleBulletList().run(),
  },
  {
    key: "numbers",
    icon: ListOrdered,
    active: (e) => e.isActive("orderedList"),
    run: (e) => e.chain().focus().toggleOrderedList().run(),
  },
  { key: "bold", icon: Bold, active: (e) => e.isActive("bold"), run: (e) => e.chain().focus().toggleBold().run() },
  { key: "italic", icon: Italic, active: (e) => e.isActive("italic"), run: (e) => e.chain().focus().toggleItalic().run() },
  { key: "code", icon: Code, active: (e) => e.isActive("code"), run: (e) => e.chain().focus().toggleCode().run() },
  {
    key: "code_block",
    icon: Braces,
    active: (e) => e.isActive("codeBlock"),
    run: (e) => e.chain().focus().toggleCodeBlock().run(),
  },
];

/** bloki i fragmenty kodu (nieparzyste elementy po `split`) zostają bez zmian */
const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/;

/**
 * Serializer koduje `&`, `<`, `>` i podkreślenia w środku słów (`x_y` → `x\_y`). Wartość pola czytają też
 * miejsca bez Markdown (listy, dane procesu, adresy), więc poza kodem cofamy to tam, gdzie ponowny odczyt
 * tekstu da to samo (nie robimy z niego znacznika HTML, cytatu ani encji).
 */
export function plainChars(md: string): string {
  return md
    .split(CODE)
    .map((part, i) =>
      i % 2
        ? part
        : part
            .replace(/(?<=[\p{L}\p{N}])\\_(?=[\p{L}\p{N}])/gu, "_")
            .replace(/&lt;(?![a-z/!?])/gi, "<")
            .replace(/(?<!^[ \t]*)&gt;/gm, ">")
            .replace(/&amp;(?!#|[a-z][a-z0-9]*;)/gi, "&"),
    )
    .join("");
}

const markdownOf = (e: Editor) => plainChars(e.getMarkdown()).replace(/\s+$/, "");

/** konstrukcje Markdown spoza edytora: tabele, HTML, obrazy, linki, nagłówki 4 do 6, blok kodu z językiem */
const UNSUPPORTED = [/^\s*\|.*\|\s*$/m, /<\/?[a-z][a-z0-9-]*(\s[^>]*)?\/?>/i, /!\[[^\]]*\]\(/, /\[[^\]]+\]\([^)]+\)/, /^#{4,6}\s/m, /^```[^\s`]+/m];

export function hasUnsupportedMarkdown(md: string): boolean {
  return UNSUPPORTED.some((re) => re.test(md));
}

const DIVIDERS = new Set([2, 4, 7]);

function Toolbar({ editor }: { editor: Editor }) {
  const t = useT();
  const active = useEditorState({ editor, selector: ({ editor: e }) => ACTIONS.map((a) => a.active(e)) });
  return (
    <div
      role="toolbar"
      aria-label={t("rich.toolbar")}
      className="flex flex-wrap items-center gap-1 border-b border-border bg-raised/70 px-2 py-1.5"
    >
      {ACTIONS.map((a, i) => (
        <button
          key={a.key}
          type="button"
          aria-label={t(`rich.${a.key}`)}
          title={t(`rich.${a.key}`)}
          aria-pressed={active[i]}
          // klik nie zabiera zaznaczenia z edytora
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => a.run(editor)}
          className={cn(
            "grid h-8 w-8 place-items-center rounded-md text-muted transition-colors hover:bg-surface hover:text-text",
            DIVIDERS.has(i) && "ml-1 border-l border-border pl-2",
            active[i] && "bg-surface text-accent shadow-sm ring-1 ring-accent/20",
          )}
        >
          <a.icon size={15} aria-hidden />
        </button>
      ))}
    </div>
  );
}

/**
 * Edytor WYSIWYG dla tekstów, które czyta AI (zasady, forma wyniku, polecenia kroków): sekcje, podsekcje,
 * listy punktów i podpunktów (Tab / Shift+Tab), wyróżnienia. Wartość to Markdown — sekcje i poziomy list
 * mają własne kolory (`.rich` w `index.css`), żeby strukturę widać było od razu.
 * `onChange` — przy każdej zmianie (formularze z Zapisz), `onCommit` — po opuszczeniu pola, gdy tekst się zmienił.
 */
function RichTextFieldBase({
  label,
  value,
  onChange,
  onCommit,
  placeholder,
  error,
  minRows = 4,
  className,
  labelHidden,
  extra,
  tools,
  translateRef,
  translateFrom,
  inserts,
  info,
}: {
  /** podpowiedź przy etykiecie (ikona informacji zamiast przypisu pod polem) */
  info?: string;
  /** wstawki (np. `{link}`) do wybrania z listy, trafiają w miejsce kursora */
  inserts?: string[];
  /** odnośnik pola dla wartości w innych językach, pokazuje ikonę języków w wierszu etykiety */
  translateRef?: string;
  /** język, w którym jest wartość pola, gdy to nie język interfejsu */
  translateFrom?: string;
  /** dodatkowy przycisk w wierszu etykiety, obok przełącznika (np. asystent AI) */
  extra?: ReactNode;
  /** przyciski otoczenia w wierszu etykiety przed przełącznikiem (np. szablony zadania) */
  tools?: ReactNode;
  label: string;
  value: string;
  onChange?: (next: string) => void;
  onCommit?: (next: string) => void;
  placeholder?: string;
  error?: string | null;
  minRows?: number;
  className?: string;
  /** etykieta tylko dla czytników (np. pole w karcie o tym samym tytule) */
  labelHidden?: boolean;
}) {
  const id = useId();
  const labelId = `${id}-label`;
  const errId = `${id}-err`;
  // ostatnia wartość znana edytorowi — zmiana `value` z zewnątrz (np. po zapisie) podmienia treść tylko, gdy jest inna
  const known = useRef(value);
  const committed = useRef(value);
  const handlers = useRef({ onChange, onCommit });
  handlers.current = { onChange, onCommit };
  const t = useT();
  // tekst z formatowaniem spoza edytora startuje w trybie tekstu (ochrona treści), ale można go swobodnie przełączyć na edytor
  const [source, setSource] = useState(() => hasUnsupportedMarkdown(value));

  const editor = useEditor({
    extensions: [StarterKit.configure({ heading: { levels: [1, 2, 3] }, link: false, underline: false }), Markdown.configure({ indentation: { style: "space", size: 2 } }), Placeholder.configure({ placeholder: placeholder ?? "" })],
    content: value,
    contentType: "markdown",
    editorProps: {
      attributes: {
        role: "textbox",
        "aria-multiline": "true",
        "aria-labelledby": labelId,
        ...(error ? { "aria-invalid": "true", "aria-describedby": errId } : {}),
        class: "rich min-w-0 px-3 py-2 text-sm text-text outline-none",
        style: `min-height: ${minRows * 1.5 + 1}rem`,
        spellcheck: "false",
      },
    },
    onUpdate: ({ editor: e }) => {
      known.current = markdownOf(e);
      handlers.current.onChange?.(known.current);
    },
    onBlur: ({ editor: e }) => {
      const md = markdownOf(e);
      if (md !== committed.current) {
        committed.current = md;
        handlers.current.onCommit?.(md);
      }
    },
  });

  useEffect(() => {
    committed.current = value;
    if (!editor || value === known.current) return;
    known.current = value;
    editor.commands.setContent(value, { contentType: "markdown", emitUpdate: false });
  }, [editor, value]);

  const area = useRef<HTMLTextAreaElement>(null);
  // tryb tekstu przy samym `onCommit` musi trzymać wpisywane znaki u siebie, inaczej `value` je cofa
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const typed = (next: string) => {
    known.current = next;
    setDraft(next);
    handlers.current.onChange?.(next);
  };
  const insert = (text: string) => {
    if (!source) {
      editor?.chain().focus().insertContent({ type: "text", text }).run();
      return;
    }
    const el = area.current;
    if (!el) return;
    el.focus();
    el.setRangeText(text, el.selectionStart, el.selectionEnd, "end");
    typed(el.value);
  };

  const toSource = (next: boolean) => {
    if (!next && editor) {
      known.current = value;
      editor.commands.setContent(value, { contentType: "markdown", emitUpdate: false });
    }
    setSource(next);
  };

  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <div className={cn("flex flex-wrap items-center gap-2", labelHidden ? "justify-end" : "justify-between")}>
        <span className="flex items-center gap-1">
          <span id={labelId} className={labelHidden ? "sr-only" : "text-sm text-muted"}>
            {label}
          </span>
          {info && <InfoTip text={info} label={`${t("info.more")}: ${label}`} />}
        </span>
        <div className="ml-auto flex items-center gap-1">
          {tools}
          <div role="group" aria-label={`${t("rich.mode")}: ${label}`} className="flex gap-0.5 rounded-md border border-border p-0.5 text-xs">
          {([false, true] as const).map((m) => (
            <button
              key={String(m)}
              type="button"
              aria-pressed={source === m}
              onClick={() => toSource(m)}
              className={cn("rounded px-2 py-0.5 text-muted hover:text-text", source === m && "bg-raised text-text")}
            >
              {t(m ? "rich.mode_text" : "rich.mode_editor")}
            </button>
          ))}
          </div>
          {extra}
          {translateRef && <FieldTranslations fieldRef={translateRef} label={label} value={value} format="markdown" original={translateFrom} />}
        </div>
      </div>
      {source && hasUnsupportedMarkdown(value) && <p className="text-xs text-muted">{t("rich.unsupported")}</p>}
      <div
        className={cn(
          "overflow-hidden rounded-xl border bg-surface shadow-sm transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15",
          error ? "border-danger" : "border-field",
        )}
      >
        {source ? (
          <textarea
            ref={area}
            aria-labelledby={labelId}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errId : undefined}
            value={onChange ? value : draft}
            spellCheck={false}
            rows={Math.max(minRows, Math.min(30, value.split("\n").length + 1))}
            onChange={(e) => typed(e.target.value)}
            onBlur={(e) => {
              if (e.target.value !== committed.current) {
                committed.current = e.target.value;
                handlers.current.onCommit?.(e.target.value);
              }
            }}
            className="block w-full resize-y bg-transparent px-3 py-2 font-mono text-sm text-text outline-none"
          />
        ) : (
          <>
            {editor && <Toolbar editor={editor} />}
            <EditorContent editor={editor} />
          </>
        )}
      </div>
      {inserts && inserts.length > 0 && (
        <div role="group" aria-label={`${t("rich.inserts")}: ${label}`} className="flex flex-wrap items-center gap-1 text-xs">
          <span className="text-muted">{t("rich.inserts")}</span>
          {inserts.map((text) => (
            // klik nie zabiera kursora z pola
            <button key={text} type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => insert(text)} className="rounded-md border border-border px-2 py-0.5 font-mono text-muted hover:border-accent hover:text-text">
              {text}
            </button>
          ))}
        </div>
      )}
      {error && (
        <p id={errId} className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

/** Ten sam tekst tylko do odczytu — z kolorami sekcji i poziomów punktów jak w edytorze. */
export function RichTextView({ value, label, className }: { value: string; label?: string; className?: string }) {
  const editor = useEditor({
    editable: false,
    extensions: [StarterKit.configure({ heading: { levels: [1, 2, 3] }, link: false, underline: false }), Markdown],
    content: value,
    contentType: "markdown",
    editorProps: { attributes: { class: "rich min-w-0 text-sm text-text outline-none", ...(label ? { "aria-label": label } : {}) } },
  });
  useEffect(() => {
    if (editor && markdownOf(editor).trim() !== value.trim()) editor.commands.setContent(value, { contentType: "markdown", emitUpdate: false });
  }, [editor, value]);
  return <EditorContent editor={editor} className={className} />;
}

/** RichTextField: asystent AI w wierszu etykiety (domyślnie włączony, `assist={false}` wyłącza). */
export function RichTextField({ assist = true, suggestion, className, ...props }: Parameters<typeof RichTextFieldBase>[0] & { assist?: boolean; suggestion?: AiSuggestion }) {
  if (!assist) return <RichTextFieldBase {...props} className={className} />;
  return (
    <AiAssist inline className={className} suggestion={suggestion} label={props.label} value={props.value} format="markdown" onApply={(text) => { props.onChange?.(text); props.onCommit?.(text); }}>
      {(_busy, trigger) => <RichTextFieldBase {...props} extra={trigger} />}
    </AiAssist>
  );
}
