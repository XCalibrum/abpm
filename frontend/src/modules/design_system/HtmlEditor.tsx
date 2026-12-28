// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Edytor WYSIWYG dla treści, które czyta człowiek poza XBPM (np. e-mail z dodatku): wartość to HTML, obrazy
 * siedzą w nim jako `data:image/…`. Teksty dla AI (Markdown) to `RichTextField`.
 */
import { Markdown } from "@tiptap/markdown";
import { EditorContent, Node, useEditor, useEditorState, type Editor, type Extensions } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { Bold, Heading2, ImagePlus, Italic, Link2, List, ListOrdered, Quote, Strikethrough, Underline, type LucideIcon } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { AiAssist } from "./AiAssist";

export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

/** Tylko obrazy wstawione z pliku: adresy z sieci (np. ze schowka) nie przechodzą, więc nie ma śledzących pikseli. */
const Image = Node.create({
  name: "image",
  group: "inline",
  inline: true,
  draggable: true,
  addAttributes: () => ({ src: { default: null }, alt: { default: null } }),
  parseHTML: () => [{ tag: 'img[src^="data:image/"]' }],
  renderHTML: ({ HTMLAttributes }) => ["img", HTMLAttributes],
});

const extensions = (editable: boolean): Extensions =>
  [StarterKit.configure({ heading: { levels: [1, 2, 3] }, link: { openOnClick: !editable } }), Markdown, Image];

const ACTIONS: { key: string; icon: LucideIcon; active: (e: Editor) => boolean; run: (e: Editor) => void }[] = [
  { key: "bold", icon: Bold, active: (e) => e.isActive("bold"), run: (e) => e.chain().focus().toggleBold().run() },
  { key: "italic", icon: Italic, active: (e) => e.isActive("italic"), run: (e) => e.chain().focus().toggleItalic().run() },
  { key: "underline", icon: Underline, active: (e) => e.isActive("underline"), run: (e) => e.chain().focus().toggleUnderline().run() },
  { key: "strike", icon: Strikethrough, active: (e) => e.isActive("strike"), run: (e) => e.chain().focus().toggleStrike().run() },
  { key: "section", icon: Heading2, active: (e) => e.isActive("heading", { level: 2 }), run: (e) => e.chain().focus().toggleHeading({ level: 2 }).run() },
  { key: "bullets", icon: List, active: (e) => e.isActive("bulletList"), run: (e) => e.chain().focus().toggleBulletList().run() },
  { key: "numbers", icon: ListOrdered, active: (e) => e.isActive("orderedList"), run: (e) => e.chain().focus().toggleOrderedList().run() },
  { key: "quote", icon: Quote, active: (e) => e.isActive("blockquote"), run: (e) => e.chain().focus().toggleBlockquote().run() },
];

const button = "grid h-8 w-8 place-items-center rounded-md text-muted transition-colors hover:bg-surface hover:text-text";
const pressed = "bg-surface text-accent shadow-sm ring-1 ring-accent/20";

/** Adres z pola linku: bez protokołu to strona (https) albo adres e-mail; inne protokoły odpadają. */
export function linkHref(raw: string): string {
  const value = raw.trim();
  if (!value) return "";
  if (/^(https?:\/\/|mailto:)/i.test(value)) return value;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value)) return "";
  return value.includes("@") && !value.includes("/") ? `mailto:${value}` : `https://${value}`;
}

const readImage = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });

function Toolbar({ editor, onFiles }: { editor: Editor; onFiles: (files: File[]) => void }) {
  const t = useT();
  const active = useEditorState({ editor, selector: ({ editor: e }) => [...ACTIONS.map((a) => a.active(e)), e.isActive("link")] });
  const [link, setLink] = useState<string | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const apply = () => {
    const href = linkHref(link ?? "");
    const chain = editor.chain().focus().extendMarkRange("link");
    if (!href) chain.unsetLink().run();
    else if (editor.state.selection.empty && !editor.isActive("link")) chain.insertContent({ type: "text", text: link!.trim(), marks: [{ type: "link", attrs: { href } }] }).run();
    else chain.setLink({ href }).run();
    setLink(null);
  };
  return (
    <div role="toolbar" aria-label={t("rich.toolbar")} className="flex flex-wrap items-center gap-1 border-b border-border bg-raised/70 px-2 py-1.5">
      {ACTIONS.map((a, i) => (
        <button key={a.key} type="button" aria-label={t(`rich.${a.key}`)} title={t(`rich.${a.key}`)} aria-pressed={active[i]} onMouseDown={(e) => e.preventDefault()} onClick={() => a.run(editor)} className={cn(button, active[i] && pressed)}>
          <a.icon size={15} aria-hidden />
        </button>
      ))}
      <button type="button" aria-label={t("rich.link")} title={t("rich.link")} aria-expanded={link !== null} onMouseDown={(e) => e.preventDefault()} onClick={() => setLink(link === null ? String(editor.getAttributes("link").href ?? "") : null)} className={cn(button, active[ACTIONS.length] && pressed)}>
        <Link2 size={15} aria-hidden />
      </button>
      <button type="button" aria-label={t("rich.image")} title={t("rich.image")} onMouseDown={(e) => e.preventDefault()} onClick={() => picker.current?.click()} className={button}>
        <ImagePlus size={15} aria-hidden />
      </button>
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept={IMAGE_TYPES.join(",")}
        aria-label={t("rich.image")}
        onChange={(e) => {
          onFiles([...(e.target.files ?? [])]);
          e.target.value = "";
        }}
      />
      {link !== null && (
        <span className="flex min-w-0 flex-1 basis-64 items-center gap-1">
          <input
            aria-label={t("rich.link_address")}
            placeholder={t("rich.link_address")}
            value={link}
            onChange={(e) => setLink(e.target.value)}
            // Enter nie może wysłać formularza, w którym stoi edytor
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              e.preventDefault();
              apply();
            }}
            className="min-w-0 flex-1 rounded-md border border-field bg-surface px-2 py-1 text-sm"
          />
          <button type="button" className="link text-sm" onClick={apply}>
            {t("rich.link_apply")}
          </button>
        </span>
      )}
    </div>
  );
}

export function HtmlEditor({ label, value, onChange, minRows = 8, assist = true }: { label: string; /** HTML; pusty edytor = "" */ value: string; onChange: (html: string) => void; minRows?: number; assist?: boolean }) {
  const t = useT();
  const id = useId();
  const [error, setError] = useState<string | null>(null);
  const known = useRef(value);
  const change = useRef(onChange);
  change.current = onChange;
  const ref = useRef<Editor | null>(null);

  const insert = async (files: File[]) => {
    setError(null);
    for (const file of files) {
      if (!IMAGE_TYPES.includes(file.type) || file.size > MAX_IMAGE_BYTES) {
        setError(t("rich.image_refused", { name: file.name }));
        continue;
      }
      const src = await readImage(file);
      ref.current?.chain().focus().insertContent({ type: "image", attrs: { src, alt: file.name } }).run();
    }
  };
  const take = (list: FileList | null | undefined) => {
    const images = [...(list ?? [])].filter((f) => f.type.startsWith("image/"));
    if (images.length) void insert(images);
    return images.length > 0;
  };

  const editor = useEditor({
    extensions: extensions(true),
    content: value,
    editorProps: {
      attributes: { role: "textbox", "aria-multiline": "true", "aria-labelledby": id, class: "rich min-w-0 break-words px-3 py-2 text-sm text-text outline-none", style: `min-height: ${minRows * 1.5 + 1}rem` },
      handlePaste: (_view, event) => take(event.clipboardData?.files),
      handleDrop: (_view, event) => take((event as DragEvent).dataTransfer?.files),
    },
    onUpdate: ({ editor: e }) => {
      known.current = e.isEmpty ? "" : e.getHTML();
      change.current(known.current);
    },
  });
  ref.current = editor;

  useEffect(() => {
    if (!editor || value === known.current) return;
    known.current = value;
    editor.commands.setContent(value, { emitUpdate: false });
  }, [editor, value]);

  // asystent AI pracuje na Markdown bez obrazów (dane obrazów nie trafiają do modelu); obrazy zostają na końcu
  const text = editor && value ? editor.getMarkdown().replace(/!\[[^\]]*\]\([^)]*\)/g, "").trim() : "";
  const applyText = (markdown: string) => {
    if (!editor) return;
    const images: { type: string; attrs: Record<string, unknown> }[] = [];
    editor.state.doc.descendants((n) => {
      if (n.type.name === "image") images.push({ type: "image", attrs: { ...n.attrs } });
    });
    editor.commands.setContent(markdown, { contentType: "markdown", emitUpdate: images.length === 0 });
    if (images.length) editor.commands.insertContentAt(editor.state.doc.content.size, { type: "paragraph", content: images });
  };

  const field = (trigger: React.ReactNode) => (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span id={id} className="text-sm text-muted">
          {label}
        </span>
        {trigger}
      </div>
      <div className="overflow-hidden rounded-xl border border-field bg-surface shadow-sm transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15">
        {editor && <Toolbar editor={editor} onFiles={(files) => void insert(files)} />}
        <EditorContent editor={editor} />
      </div>
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
  if (!assist) return field(null);
  return (
    <AiAssist inline label={label} value={text} format="markdown" onApply={applyText}>
      {(_busy, trigger) => field(trigger)}
    </AiAssist>
  );
}

/** HTML tylko do odczytu. Schemat edytora przepuszcza wyłącznie to, co sam zna (bez skryptów i obcych obrazów). */
export function HtmlView({ value, label }: { value: string; label?: string }) {
  const editor = useEditor({
    editable: false,
    extensions: extensions(false),
    content: value,
    editorProps: { attributes: { class: "rich min-w-0 break-words text-sm text-text outline-none", ...(label ? { "aria-label": label } : {}) } },
  });
  useEffect(() => {
    editor?.commands.setContent(value, { emitUpdate: false });
  }, [editor, value]);
  return <EditorContent editor={editor} />;
}
