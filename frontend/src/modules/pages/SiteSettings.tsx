// SPDX-License-Identifier: LicenseRef-ABPM
/** Ustawienia klocków wizytówki i sekcji: same pola do wypełnienia i przeciągane pozycje, bez kodu. */
import { GripVertical, ImagePlus, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button, Card, ChoiceField, ImagePicker, InputField, RichTextField, Segmented, Switch, imageUrl } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { itemRef, textRef } from "./localize";
import { PageField } from "./NavSettings";
import { movedTo, newItem, PAGE_LINK, type Background, type Component, type SiteItem } from "./pagesApi";

type Patch = (patch: Partial<Component>) => void;

/** Kotwica z nazwy sekcji: małe litery bez polskich znaków, cyfry i myślniki. */
export function anchorFrom(text: string, taken: string[]): string {
  const plain = text.toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[̀-ͯ]/g, "");
  const base = plain.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 34) || "sekcja";
  let name = base;
  for (let n = 2; taken.includes(name); n += 1) name = `${base}-${n}`;
  return name;
}

export function ImageChoice({ label, value, onChange }: { label: string; value: string; onChange: (id: string) => void }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">{label}</span>
      <div className="flex flex-wrap items-center gap-2">
        {value && <img src={imageUrl(value)} alt="" className="h-12 w-20 rounded border border-border object-contain" />}
        <Button aria-label={`${t(value ? "image.change" : "image.choose")}: ${label}`} onClick={() => setPicking(true)}>
          <ImagePlus size={14} aria-hidden /> {t(value ? "image.change" : "image.choose")}
        </Button>
        {value && (
          <Button variant="ghost" aria-label={`${t("image.remove")}: ${label}`} onClick={() => onChange("")}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )}
      </div>
      {picking && (
        <ImagePicker
          current={value}
          onClose={() => setPicking(false)}
          onPick={(img) => {
            setPicking(false);
            onChange(img.id);
          }}
        />
      )}
    </div>
  );
}

type Kind = "none" | "anchor" | "page" | "url" | "email" | "tel";
const PREFIX: Record<"url" | "email" | "tel", string> = { url: "https://", email: "mailto:", tel: "tel:" };

function kindOf(link: string): Kind {
  if (!link) return "none";
  if (link.startsWith("#")) return "anchor";
  if (link.startsWith(PAGE_LINK)) return "page";
  if (link.startsWith("mailto:")) return "email";
  if (link.startsWith("tel:")) return "tel";
  return "url";
}

interface Links {
  /** sekcje strony, do których można przewinąć */
  sections: Component[];
  /** nadaje sekcji kotwicę i oddaje ją */
  anchorOf: (section: Component) => string;
  pageId?: string;
}

/** Cel linku wybierany po ludzku: sekcja na tej stronie, strona w XBPM, adres, e-mail albo telefon. */
export function LinkField({ label, value, onChange, links }: { label: string; value: string; onChange: (link: string) => void; links: Links }) {
  const t = useT();
  const [chosen, setChosen] = useState<Kind | null>(null);
  // puste „page:” nie istnieje, więc wybrany rodzaj bez wartości pamiętamy osobno
  const kind = value ? kindOf(value) : (chosen ?? "none");
  const rest = kind === "url" || kind === "email" || kind === "tel" ? (kind === "url" ? value : value.slice(PREFIX[kind].length)) : "";
  const bad = kind === "url" && !!value && !/^https?:\/\/[^\s\\]+$/.test(value);
  return (
    <div className="space-y-2">
      <div className="space-y-1">
        <span className="block text-sm text-muted">{label}</span>
        <ChoiceField
          modal
          label={label}
          value={kind}
          onChange={(v) => {
            setChosen(v as Kind);
            onChange("");
          }}
          choices={(["none", "anchor", "page", "url", "email", "tel"] as Kind[]).map((k) => ({ value: k, label: t(`pages.site.link.${k}`) }))}
        />
      </div>
      {kind === "anchor" && (
        <ChoiceField
          modal
          label={t("pages.site.section_pick")}
          value={links.sections.find((s) => s.anchor && `#${s.anchor}` === value)?.id ?? null}
          choices={links.sections.map((s) => ({ value: s.id, label: s.title }))}
          onChange={(id) => {
            const section = links.sections.find((s) => s.id === id);
            if (section) onChange(`#${links.anchorOf(section)}`);
          }}
        />
      )}
      {kind === "page" && <PageField label={t("pages.c.target_page")} value={value.slice(PAGE_LINK.length)} exclude={links.pageId} onChange={(id) => onChange(id ? `${PAGE_LINK}${id}` : "")} />}
      {(kind === "url" || kind === "email" || kind === "tel") && (
        <InputField
          label={t(`pages.site.link_value.${kind}`)}
          value={rest}
          placeholder={kind === "url" ? "https://" : kind === "email" ? "biuro@firma.pl" : "+48123456789"}
          error={bad ? t("pages.problem.url") : undefined}
          onChange={(v) => {
            const clean = v.trim().replace(kind === "tel" ? /\s+/g : /^$/, "");
            onChange(!clean ? "" : kind === "url" ? clean : `${PREFIX[kind]}${clean}`);
          }}
        />
      )}
    </div>
  );
}

/** Krótka lista wpisywana pozycja po pozycji (np. punkty w kaflu), z usuwaniem każdej. */
function PointsField({ label, value, translateRef, onChange }: { label: string; value: string[]; translateRef?: (n: number) => string | undefined; onChange: (next: string[]) => void }) {
  const t = useT();
  return (
    <div role="group" aria-label={label} className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm text-muted">{label}</span>
        <Button variant="ghost" aria-label={`${t("pages.site.add_point")}: ${label}`} title={t("pages.site.add_point")} disabled={value.length >= 20} onClick={() => onChange([...value, ""])}>
          <Plus size={14} aria-hidden />
        </Button>
      </div>
      <ul className="space-y-2">
        {value.map((point, n) => (
          <li key={n} className="flex items-end gap-1">
            <div className="min-w-0 flex-1">
              <InputField label={t("pages.site.point_n", { n: n + 1 })} value={point} translateRef={point ? translateRef?.(n) : undefined} onChange={(v) => onChange(value.map((p, i) => (i === n ? v : p)))} />
            </div>
            <Button variant="ghost" aria-label={`${t("common.delete")}: ${t("pages.site.point_n", { n: n + 1 })}`} onClick={() => onChange(value.filter((_, i) => i !== n))}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

type ItemKey = "points" | "title" | "text" | "badge" | "value" | "unit" | "image_id" | "link_label" | "link" | "primary" | "group";
const FIELDS: Partial<Record<Component["type"], ItemKey[]>> = {
  navbar: ["title", "link", "primary"],
  hero: ["title", "link", "primary"],
  cards: ["title", "badge", "value", "unit", "text", "points", "image_id", "link_label", "link", "primary"],
  faq: ["title", "text"],
  footer: ["title", "link", "group"],
};

/** Pozycje klocka: dodawanie z nagłówka, kolejność przeciąganiem. */
function Items({ pageId, c, links, onChange }: { pageId?: string; c: Component; links: Links; onChange: Patch }) {
  const t = useT();
  const items = c.items ?? [];
  const from = useRef<number | null>(null);
  const keys = FIELDS[c.type] ?? [];
  const set = (id: string, change: Partial<SiteItem>) => onChange({ items: items.map((i) => (i.id === id ? { ...i, ...change } : i)) });
  const ref = (i: SiteItem, key: string) => (pageId && i[key as keyof SiteItem] ? itemRef(pageId, c.id, i.id, key) : undefined);
  const text = (i: SiteItem, key: "title" | "badge" | "value" | "unit" | "link_label" | "group") => (
    <InputField label={t(`pages.site.item.${c.type}.${key}`)} value={i[key]} translateRef={ref(i, key)} onChange={(v) => set(i.id, { [key]: v })} />
  );
  return (
    <Card
      title={t(`pages.site.items.${c.type}`)}
      collapseKey="page.site.items"
      actions={
        <Button variant="ghost" aria-label={t("pages.site.add_item")} title={t("pages.site.add_item")} onClick={() => onChange({ items: [...items, newItem(items)] })} disabled={items.length >= 40}>
          <Plus size={14} aria-hidden />
        </Button>
      }
    >
      {items.length === 0 && <p className="text-sm text-muted">{t("pages.site.no_items")}</p>}
      <ul className="space-y-3">
        {items.map((i, n) => {
          const name = i.title || t("pages.site.item_n", { n: n + 1 });
          return (
            <li
              key={i.id}
              className="flex items-start gap-1.5"
              onDragOver={(e) => from.current !== null && e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (from.current !== null) onChange({ items: movedTo(items, from.current, n) });
                from.current = null;
              }}
            >
              <button
                type="button"
                draggable
                aria-label={`${t("pages.drag")}: ${name}`}
                title={t("pages.drag")}
                onDragStart={(e) => {
                  e.dataTransfer.setData("text/plain", i.id);
                  from.current = n;
                }}
                onDragEnd={() => (from.current = null)}
                className="mt-2 grid h-8 w-7 shrink-0 cursor-grab place-items-center rounded text-muted hover:bg-raised"
              >
                <GripVertical size={14} aria-hidden />
              </button>
              <Card
                className="min-w-0 flex-1"
                title={name}
                initialCollapsed={!!i.title}
                actions={
                  <Button variant="ghost" aria-label={`${t("common.delete")}: ${name}`} onClick={() => onChange({ items: items.filter((x) => x.id !== i.id) })}>
                    <Trash2 size={14} aria-hidden />
                  </Button>
                }
              >
                <div className="space-y-3">
                  {text(i, "title")}
                  {keys.includes("value") && (
                    <div className="grid gap-3 sm:grid-cols-3">
                      {text(i, "badge")}
                      {text(i, "value")}
                      {text(i, "unit")}
                    </div>
                  )}
                  {keys.includes("text") && <RichTextField label={t(`pages.site.item.${c.type}.text`)} value={i.text} translateRef={ref(i, "text")} onChange={(v) => set(i.id, { text: v })} minRows={3} />}
                  {keys.includes("points") && <PointsField label={t("pages.site.points")} value={i.points ?? []} translateRef={(n) => (pageId ? itemRef(pageId, c.id, i.id, `p:${n}`) : undefined)} onChange={(points) => set(i.id, { points })} />}
                  {keys.includes("image_id") && <ImageChoice label={t("pages.site.image")} value={i.image_id} onChange={(image_id) => set(i.id, { image_id })} />}
                  {keys.includes("link_label") && text(i, "link_label")}
                  {keys.includes("link") && <LinkField label={t("pages.site.link")} value={i.link} links={links} onChange={(link) => set(i.id, { link })} />}
                  {keys.includes("group") && text(i, "group")}
                  {keys.includes("primary") && <Switch checked={i.primary} onChange={(primary) => set(i.id, { primary })} label={t(`pages.site.item.${c.type}.primary`)} />}
                </div>
              </Card>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

/** Wybór z widocznym podpisem: sam `Segmented` ma nazwę tylko dla czytnika ekranu. */
function Choice<T extends string>({ label, value, values, name, onChange }: { label: string; value: T; values: readonly T[]; name: (v: T) => string; onChange: (v: T) => void }) {
  return (
    <div className="space-y-1">
      <span aria-hidden className="block text-sm text-muted">
        {label}
      </span>
      <Segmented<T> label={label} value={value} onChange={onChange} options={values.map((v) => ({ value: v, label: name(v) }))} />
    </div>
  );
}

const DESKTOP_WIDTH = 1024;

/** Podgląd w wąskiej kolumnie: układ jak na szerokim ekranie, pomniejszony do szerokości kolumny. */
function Fit({ children }: { children: ReactNode }) {
  const [el, setEl] = useState<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    if (!el || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => setWidth(el.clientWidth));
    watch.observe(el);
    return () => watch.disconnect();
  }, [el]);
  return (
    <div ref={setEl} className="min-w-0 overflow-hidden">
      <div style={width > 0 && width < DESKTOP_WIDTH ? { width: DESKTOP_WIDTH, zoom: width / DESKTOP_WIDTH } : undefined}>{children}</div>
    </div>
  );
}

/** Podwidok klocka wizytówki: ustawienia, pozycje i podgląd (przy kaflach obok pozycji). */
export function SiteSettings({ pageId, c, components, onChange, onSection, preview }: { pageId?: string; c: Component; components: Component[]; onChange: Patch; /** zmiana sekcji (nadanie kotwicy) */ onSection: (id: string, patch: Partial<Component>) => void; preview: ReactNode }) {
  const t = useT();
  const sections = components.filter((x) => x.type === "section" && x.title);
  const links: Links = {
    pageId,
    sections,
    anchorOf: (s) => {
      if (s.anchor) return s.anchor;
      const anchor = anchorFrom(s.title, sections.map((x) => x.anchor ?? ""));
      onSection(s.id, { anchor });
      return anchor;
    },
  };
  const ref = (key: "eyebrow" | "accent" | "note" | "text") => (pageId && c[key] ? textRef(pageId, c.id, key) : undefined);
  const field = (label: string, key: "eyebrow" | "accent") => <InputField label={t(label)} value={c[key] ?? ""} translateRef={ref(key)} onChange={(v) => onChange({ [key]: v })} />;
  return (
    <>
      <Card title={t("pages.site.settings")} collapseKey="page.site.settings">
        <div className="space-y-3">
          {c.type === "hero" && field("pages.site.eyebrow", "eyebrow")}
          <InputField label={t(`pages.site.title.${c.type}`)} value={c.title} translateRef={pageId && c.title ? `page:${pageId}:c:${c.id}:title` : undefined} onChange={(title) => onChange({ title })} />
          {c.type === "hero" && field("pages.site.accent", "accent")}
          {(c.type === "hero" || c.type === "footer") && <RichTextField label={t(`pages.site.lead.${c.type}`)} value={c.text} translateRef={ref("text")} onChange={(text) => onChange({ text })} minRows={2} />}
          {c.type === "hero" && <PointsField label={t("pages.site.hero_points")} value={c.points ?? []} translateRef={(n) => (pageId ? textRef(pageId, c.id, `p:${n}`) : undefined)} onChange={(points) => onChange({ points })} />}
          {c.type === "footer" && <InputField label={t("pages.site.footer_note")} value={c.note ?? ""} translateRef={ref("note")} onChange={(note) => onChange({ note })} />}
          {(c.type === "hero" || c.type === "navbar" || c.type === "footer") && <ImageChoice label={t(c.type === "hero" ? "pages.site.image" : "pages.site.logo")} value={c.image_id} onChange={(image_id) => onChange({ image_id })} />}
          {c.type === "hero" && <Choice<"left" | "center"> label={t("pages.site.align")} value={c.align ?? "left"} values={["left", "center"]} name={(v) => t(`pages.site.align.${v}`)} onChange={(align) => onChange({ align })} />}
          {c.type === "cards" && <Choice<string> label={t("pages.site.per_row")} value={String(c.layout_columns)} values={["1", "2", "3", "4"]} name={(v) => v} onChange={(v) => onChange({ layout_columns: Number(v) })} />}
        </div>
      </Card>
      {c.type === "cards" ? (
        <div className="grid items-start gap-4 xl:grid-cols-2">
          <Items pageId={pageId} c={c} links={links} onChange={onChange} />
          <Card className="xl:sticky xl:top-4" title={t("pages.site.preview")} collapseKey="page.site.preview">
            <Fit>{preview}</Fit>
          </Card>
        </div>
      ) : (
        <>
          <Items pageId={pageId} c={c} links={links} onChange={onChange} />
          <Card title={t("pages.site.preview")} collapseKey="page.site.preview">
            {preview}
          </Card>
        </>
      )}
    </>
  );
}

const BACKGROUNDS: Background[] = ["none", "soft", "accent", "dark", "gradient", "image"];

/** Wygląd sekcji ustawiany klikaniem: tło, odstępy, wyrównanie, nagłówek i kotwica. */
export function SectionSettings({ pageId, c, onChange }: { pageId?: string; c: Component; onChange: Patch }) {
  const t = useT();
  const ref = (key: "eyebrow" | "text") => (pageId && c[key] ? textRef(pageId, c.id, key) : undefined);
  const segment = <T extends string>(key: "spacing" | "align" | "content_width", values: readonly T[], value: T) => (
    <Choice<T> label={t(`pages.site.${key}`)} value={value} values={values} name={(v) => t(`pages.site.${key}.${v}`)} onChange={(v) => onChange({ [key]: v })} />
  );
  return (
    <div className="space-y-3">
      <Switch checked={!!c.hide_title} onChange={(hide_title) => onChange({ hide_title })} label={t("pages.site.hide_title")} />
      {!c.hide_title && (
        <>
          <InputField label={t("pages.site.eyebrow")} value={c.eyebrow ?? ""} translateRef={ref("eyebrow")} onChange={(eyebrow) => onChange({ eyebrow })} />
          <InputField label={t("pages.site.section_text")} value={c.text} translateRef={ref("text")} onChange={(text) => onChange({ text })} />
        </>
      )}
      <Choice<Background> label={t("pages.site.background")} value={c.background ?? "none"} values={BACKGROUNDS} name={(v) => t(`pages.site.background.${v}`)} onChange={(background) => onChange({ background })} />
      {c.background === "image" && <ImageChoice label={t("pages.site.background_image")} value={c.image_id} onChange={(image_id) => onChange({ image_id })} />}
      {segment("spacing", ["s", "m", "l"] as const, c.spacing ?? "m")}
      {segment("align", ["left", "center"] as const, c.align ?? "left")}
      {segment("content_width", ["narrow", "normal", "full"] as const, c.content_width ?? "normal")}
    </div>
  );
}
