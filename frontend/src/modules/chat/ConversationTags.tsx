// SPDX-License-Identifier: LicenseRef-ABPM
import { Tag, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { ConversationSummary, TagCount } from "./chatApi";

export function setTags(c: ConversationSummary, tags: string[]) {
  return api<ConversationSummary>(`/conversations/${c.id}`, { method: "PATCH", body: { tags } });
}

/** Tagi tej osoby z liczbą rozmów (z `agentId` tylko z rozmów z tym agentem). */
export function loadTags(agentId?: string) {
  return api<{ items: TagCount[] }>(agentId ? `/conversation-tags?agent_id=${encodeURIComponent(agentId)}` : "/conversation-tags").then(
    (r) => r.items,
    () => [] as TagCount[],
  );
}

const same = (a: string, b: string) => a.toLocaleLowerCase() === b.toLocaleLowerCase();

/** Tagi rozmowy na liście: klik w tag zawęża listę, krzyżyk go usuwa, ikona dodaje nowy z podpowiedziami. */
export function ConversationTagsEdit({ conv, suggestions, onChanged, onPick }: { conv: ConversationSummary; suggestions: string[]; onChanged: (c: ConversationSummary) => void; onPick: (tag: string) => void }) {
  const t = useT();
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const tags = conv.tags ?? [];
  const save = async (next: string[]) => {
    try {
      setError(null);
      onChanged(await setTags(conv, next));
      return true;
    } catch (e) {
      setError(humanMessage(e));
      return false;
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-1">
      {tags.map((tag) => (
        <span key={tag} className="inline-flex items-center rounded-full border border-border bg-raised text-xs text-muted">
          <button type="button" onClick={() => onPick(tag)} title={t("chat.tags.pick", { tag })} className="py-0.5 pl-2 pr-1 hover:text-text">
            #{tag}
          </button>
          <button type="button" aria-label={t("chat.tags.remove", { tag, title: conv.title })} title={t("chat.tags.remove", { tag, title: conv.title })} onClick={() => void save(tags.filter((x) => x !== tag))} className="rounded-full p-0.5 pr-1.5 hover:text-danger">
            <X size={11} aria-hidden />
          </button>
        </span>
      ))}
      {adding ? (
        <TagInput
          exclude={tags}
          suggestions={suggestions}
          onDone={async (tag) => {
            if (tag === null) return setAdding(false);
            if (await save([...tags.filter((x) => !same(x, tag)), tag])) setAdding(false);
          }}
        />
      ) : (
        <button type="button" aria-label={t("chat.tags.add", { title: conv.title })} title={t("chat.tags.add", { title: conv.title })} onClick={() => setAdding(true)} className="rounded p-0.5 text-muted hover:bg-raised hover:text-text">
          <Tag size={12} aria-hidden />
        </button>
      )}
      {error && <span className="text-xs text-danger">{error}</span>}
    </div>
  );
}

/** Pole nowego tagu z podpowiedziami istniejących tagów: Enter dodaje, Esc anuluje. */
function TagInput({ exclude, suggestions, onDone }: { exclude: string[]; suggestions: string[]; onDone: (tag: string | null) => void | Promise<void> }) {
  const t = useT();
  const list = useId();
  const [value, setValue] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => input.current?.focus(), []);
  const options = suggestions.filter((s) => !exclude.some((x) => same(x, s)));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const tag = value.trim().replace(/^#/, "");
    void onDone(tag ? (options.find((s) => same(s, tag)) ?? tag) : null);
  };
  return (
    <form onSubmit={submit} className="inline-flex">
      <input
        ref={input}
        aria-label={t("chat.tags.new")}
        placeholder={t("chat.tags.new")}
        list={list}
        value={value}
        maxLength={40}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && void onDone(null)}
        onBlur={() => !value.trim() && void onDone(null)}
        className="w-36 rounded-md border border-field bg-surface px-2 py-0.5 text-xs"
      />
      <datalist id={list}>
        {options.map((s) => (
          <option key={s} value={s} />
        ))}
      </datalist>
    </form>
  );
}

/** Wybór tagów w filtrze listy (rozmowa z którymkolwiek z wybranych). Przy wielu tagach pole zawęża przyciski. */
export function TagFilter({ tags, selected, onChange }: { tags: TagCount[]; selected: string[]; onChange: (next: string[]) => void }) {
  const t = useT();
  const [find, setFind] = useState("");
  if (tags.length === 0) return <p className="text-xs text-muted">{t("chat.tags.none")}</p>;
  const needle = find.trim().toLocaleLowerCase();
  const shown = tags.filter((x) => selected.some((s) => same(s, x.tag)) || x.tag.toLocaleLowerCase().includes(needle));
  return (
    <div className="space-y-1.5">
      {tags.length > 12 && (
        <input type="search" aria-label={t("chat.tags.find")} placeholder={t("chat.tags.find")} value={find} onChange={(e) => setFind(e.target.value)} className="w-full rounded-md border border-field bg-surface px-2.5 py-1 text-sm" />
      )}
      <div role="group" aria-label={t("chat.tags")} className="flex flex-wrap gap-1">
        {shown.map(({ tag, count }) => {
          const on = selected.some((s) => same(s, tag));
          return (
            <button
              key={tag}
              type="button"
              aria-pressed={on}
              onClick={() => onChange(on ? selected.filter((s) => !same(s, tag)) : [...selected, tag])}
              className={cn("rounded-full border px-2 py-0.5 text-xs", on ? "border-accent bg-accent/10 text-accent" : "border-border text-muted hover:text-text")}
            >
              #{tag} <span className="opacity-70">{count}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
