// SPDX-License-Identifier: LicenseRef-ABPM
import { EditorContent, useEditor, useEditorState, type Editor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { Bold, Italic, List, ListOrdered, Maximize2, MessageSquare, Minimize2, Pencil, Strikethrough, Trash2, Underline as UnderlineIcon, X, type LucideIcon } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";
import type { ShareKind } from "./ShareDialog";

/** Element, do którego są komentarze (rodzaje jak w udostępnianiu). */
export interface CommentTarget {
  /** rodzaj elementu; `result` to wynik zadania (widzi go tylko właściciel) */
  kind: ShareKind | "result";
  id: string;
}

export interface CommentItem {
  id: string;
  author: string;
  body: string;
  created_at: string;
  edited_at: string | null;
  mine: boolean;
}

const STORE = "abpm.comments.open";

/** Zapamiętane ustawienie: czy kolumna komentarzy jest otwarta (wspólne dla wszystkich ekranów). */
export function savedCommentsOpen(): boolean {
  try {
    return localStorage.getItem(STORE) === "1";
  } catch {
    return false;
  }
}

export function saveCommentsOpen(open: boolean) {
  try {
    localStorage.setItem(STORE, open ? "1" : "0");
  } catch {
    /* bez zapisu kolumna działa do odświeżenia karty */
  }
}

/** Wygląd treści komentarza (HTML oczyszczony przez serwer) i pola edytora. */
const BODY = "text-sm leading-6 [&_a]:text-accent [&_a]:underline [&_blockquote]:border-l-2 [&_blockquote]:border-border [&_blockquote]:pl-3 [&_blockquote]:text-muted [&_code]:rounded [&_code]:bg-raised [&_code]:px-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-1 [&_pre]:whitespace-pre-wrap [&_pre]:break-words [&_pre]:rounded [&_pre]:bg-raised [&_pre]:p-2 [&_ul]:list-disc [&_ul]:pl-5 break-words";

interface Tool {
  key: string;
  icon: LucideIcon;
  active: (e: Editor) => boolean;
  run: (e: Editor) => void;
}

const TOOLS: Tool[] = [
  { key: "bold", icon: Bold, active: (e) => e.isActive("bold"), run: (e) => e.chain().focus().toggleBold().run() },
  { key: "italic", icon: Italic, active: (e) => e.isActive("italic"), run: (e) => e.chain().focus().toggleItalic().run() },
  { key: "underline", icon: UnderlineIcon, active: (e) => e.isActive("underline"), run: (e) => e.chain().focus().toggleUnderline().run() },
  { key: "strike", icon: Strikethrough, active: (e) => e.isActive("strike"), run: (e) => e.chain().focus().toggleStrike().run() },
  { key: "bullets", icon: List, active: (e) => e.isActive("bulletList"), run: (e) => e.chain().focus().toggleBulletList().run() },
  { key: "numbers", icon: ListOrdered, active: (e) => e.isActive("orderedList"), run: (e) => e.chain().focus().toggleOrderedList().run() },
];

function Toolbar({ editor }: { editor: Editor }) {
  const t = useT();
  const active = useEditorState({ editor, selector: ({ editor: e }) => TOOLS.map((x) => x.active(e)) });
  return (
    <div role="toolbar" aria-label={t("rich.toolbar")} className="flex flex-wrap items-center gap-1 border-b border-border bg-raised/70 px-2 py-1">
      {TOOLS.map((x, i) => (
        <button
          key={x.key}
          type="button"
          aria-label={t(`comments.tool.${x.key}`)}
          title={t(`comments.tool.${x.key}`)}
          aria-pressed={active[i]}
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => x.run(editor)}
          className={cn("grid h-7 w-7 place-items-center rounded-md text-muted transition-colors hover:bg-surface hover:text-text", active[i] && "bg-surface text-accent ring-1 ring-accent/20")}
        >
          <x.icon size={14} aria-hidden />
        </button>
      ))}
    </div>
  );
}

/** Prosty edytor WYSIWYG komentarza: pogrubienie, kursywa, podkreślenie, przekreślenie i listy. Wartość to HTML. */
export function CommentEditor({ value, onChange, label, minRows = 3 }: { value: string; onChange: (html: string) => void; label: string; minRows?: number }) {
  const editor = useEditor({
    extensions: [StarterKit.configure({ heading: false, codeBlock: false, horizontalRule: false, link: { openOnClick: false, autolink: true } })],
    content: value,
    editorProps: {
      attributes: {
        role: "textbox",
        "aria-multiline": "true",
        "aria-label": label,
        class: cn("min-w-0 px-3 py-2 outline-none", BODY),
        style: `min-height: ${minRows * 1.5 + 1}rem`,
      },
    },
    onUpdate: ({ editor: e }) => onChange(e.isEmpty ? "" : e.getHTML()),
  });
  // czyszczenie z zewnątrz (po dodaniu komentarza)
  useEffect(() => {
    if (editor && value === "" && !editor.isEmpty) editor.commands.clearContent(false);
  }, [editor, value]);
  if (!editor) return null;
  return (
    <div className="overflow-hidden rounded-xl border border-field bg-surface shadow-sm transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15">
      <Toolbar editor={editor} />
      <EditorContent editor={editor} />
    </div>
  );
}

const when = (iso: string) => new Date(iso).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" });

function Entry({ item, onEdit, onDelete }: { item: CommentItem; onEdit: () => void; onDelete: () => void }) {
  const t = useT();
  return (
    <li className="rounded-lg border border-border bg-surface p-3">
      <div className="mb-1 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{item.author}</p>
          <p className="text-[11px] text-muted">
            {when(item.created_at)}
            {item.edited_at && ` · ${t("comments.edited")}`}
          </p>
        </div>
        {item.mine && (
          <div className="flex shrink-0 gap-0.5">
            <button type="button" aria-label={t("comments.edit")} title={t("comments.edit")} onClick={onEdit} className="grid h-7 w-7 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
              <Pencil size={14} aria-hidden />
            </button>
            <button type="button" aria-label={t("comments.delete")} title={t("comments.delete")} onClick={onDelete} className="grid h-7 w-7 place-items-center rounded-md text-muted hover:bg-raised hover:text-danger">
              <Trash2 size={14} aria-hidden />
            </button>
          </div>
        )}
      </div>
      <div className={BODY} dangerouslySetInnerHTML={{ __html: item.body }} />
    </li>
  );
}

/** Kolumna komentarzy elementu: lista, dodawanie nowego, zmiana i usuwanie własnych. Można ją poszerzyć. */
export function CommentsPanel({ target, onClose, onCount }: { target: CommentTarget; onClose: () => void; onCount?: (n: number) => void }) {
  const t = useT();
  const base = `/comments/${target.kind}/${target.id}`;
  const [items, setItems] = useState<CommentItem[] | null>(null);
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState<{ id: string; body: string } | null>(null);
  const [removing, setRemoving] = useState<CommentItem | null>(null);
  const [wide, setWide] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<CommentItem[]>(base).then(
      (rows) => {
        setItems(rows);
        onCount?.(rows.length);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [base, onCount]);
  useEffect(load, [load]);

  const run = async (job: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await job();
      load();
      return true;
    } catch (e) {
      setError(humanMessage(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const add = async () => {
    if (await run(() => api(base, { method: "POST", body: { body: draft } }))) setDraft("");
  };
  const save = async () => {
    if (editing && (await run(() => api(`${base}/${editing.id}`, { method: "PUT", body: { body: editing.body } })))) setEditing(null);
  };

  return (
    <aside aria-label={t("comments.title")} className={cn("flex min-w-0 shrink-0 flex-col gap-3 rounded-xl border border-border bg-raised/40 p-3 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto lg:overflow-x-hidden", wide ? "w-full lg:w-[44rem]" : "w-full lg:w-[22rem]")}>
      <div className="flex items-center gap-2">
        <MessageSquare size={16} className="text-accent" aria-hidden />
        <h2 className="min-w-0 flex-1 truncate text-sm font-semibold">{t("comments.title")}</h2>
        <button type="button" aria-label={wide ? t("comments.narrow") : t("comments.widen")} title={wide ? t("comments.narrow") : t("comments.widen")} onClick={() => setWide(!wide)} className="hidden h-7 w-7 place-items-center rounded-md text-muted hover:bg-raised hover:text-text lg:grid">
          {wide ? <Minimize2 size={14} aria-hidden /> : <Maximize2 size={14} aria-hidden />}
        </button>
        <button type="button" aria-label={t("comments.close")} title={t("comments.close")} onClick={onClose} className="grid h-7 w-7 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
          <X size={14} aria-hidden />
        </button>
      </div>
      {error && (
        <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-2 py-1.5 text-xs text-danger">
          {error}
        </p>
      )}
      {items && items.length === 0 && <p className="text-sm text-muted">{t("comments.empty")}</p>}
      <ul className="flex flex-col gap-2">
        {(items ?? []).map((c) =>
          editing?.id === c.id ? (
            <li key={c.id} className="space-y-2 rounded-lg border border-accent/40 bg-surface p-3">
              <CommentEditor label={t("comments.edit")} value={editing.body} onChange={(body) => setEditing({ id: c.id, body })} />
              <div className="flex justify-end gap-2">
                <Button variant="ghost" onClick={() => setEditing(null)}>
                  {t("common.cancel")}
                </Button>
                <Button variant="primary" busy={busy} disabled={!editing.body} onClick={() => void save()}>
                  {t("common.save")}
                </Button>
              </div>
            </li>
          ) : (
            <Entry key={c.id} item={c} onEdit={() => setEditing({ id: c.id, body: c.body })} onDelete={() => setRemoving(c)} />
          ),
        )}
      </ul>
      <div className="space-y-2">
        <CommentEditor label={t("comments.new")} value={draft} onChange={setDraft} minRows={wide ? 6 : 3} />
        <div className="flex justify-end">
          <Button variant="primary" busy={busy} disabled={!draft} onClick={() => void add()}>
            {t("comments.add")}
          </Button>
        </div>
      </div>
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(o) => !o && setRemoving(null)}
        title={t("comments.delete_title")}
        message={t("comments.delete_message")}
        confirmLabel={t("comments.delete")}
        busy={busy}
        onConfirm={async () => {
          if (removing && (await run(() => api(`${base}/${removing.id}`, { method: "DELETE" })))) setRemoving(null);
        }}
      />
    </aside>
  );
}

/** Ikona w nagłówku ekranu: otwiera i zamyka kolumnę komentarzy. Licznik pokazuje, ile ich jest. */
export function CommentsToggle({ open, onToggle, count }: { open: boolean; onToggle: () => void; count: number | null }) {
  const t = useT();
  return (
    <button
      type="button"
      aria-label={t("comments.title")}
      title={t("comments.title")}
      aria-pressed={open}
      onClick={onToggle}
      className={cn("relative grid h-9 w-9 place-items-center rounded-md text-muted transition-colors hover:bg-raised hover:text-text", open && "bg-raised text-accent")}
    >
      <MessageSquare size={18} aria-hidden />
      {count ? (
        <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-accent px-1 text-center text-[10px] font-semibold leading-4 text-white">{count > 99 ? "99+" : count}</span>
      ) : null}
    </button>
  );
}
