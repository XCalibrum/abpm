// SPDX-License-Identifier: LicenseRef-ABPM
/** Galeria: siatka kafelków, rzędy kategorii (przewijane strzałkami, bez poziomego paska) i pokaz slajdów. */
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, LoadingOver, ProgressIndicator } from "@/modules/design_system";
import { api, apiUrl, humanMessage } from "@/shared/api";
import { guestHeaders, guestSession } from "@/modules/shell/GuestGate";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { RECORD_PARAM, type Component } from "./pagesApi";
import { useData } from "./useData";
import { usePageApi } from "./pageApi";

export interface CardItem {
  id: string;
  title: string;
  lines: { key: string; label: string; value: unknown }[];
  media: { type: "image" | "video"; file: string } | null;
}
interface Row {
  key: string;
  label: string;
  items: CardItem[];
  total: number;
}
interface GalleryData {
  items?: CardItem[];
  total?: number;
  rows?: Row[];
  categories?: number;
  next?: number;
}

export interface AppProps {
  pageId: string;
  c: Component;
  params: Record<string, string>;
  /** strona otwierana kliknięciem (widoczna dla oglądającego) */
  target?: string;
  version: number;
}

const paramsQuery = (params: Record<string, string>, extra: Record<string, string> = {}) => {
  const q = new URLSearchParams({ ...(Object.keys(params).length ? { params: JSON.stringify(params) } : {}), ...extra });
  return q.toString() ? `?${q.toString()}` : "";
};

/** Doczytanie kolejnych kafelków jednej kolumny albo rzędu. */
export const loadMore = (base: string, c: Component, params: Record<string, string>, offset: number, column?: string) =>
  api<{ items: CardItem[]; total: number }>(`${base}/components/${c.id}/data${paramsQuery(params, { offset: String(offset), ...(column !== undefined ? { column } : {}) })}`);

export function CardTitle({ item, to }: { item: CardItem; to?: string }) {
  const t = useT();
  const title = item.title || t("pages.open_record");
  return to ? (
    <Link to={to} className="link block break-words text-sm font-semibold">
      {title}
    </Link>
  ) : (
    <span className="block break-words text-sm font-semibold">{title}</span>
  );
}

export function CardLines({ item }: { item: CardItem }) {
  return (
    <>
      {item.lines
        .filter((l) => l.value !== "" && l.value !== null)
        .map((l) => (
          <span key={l.key} className="block truncate text-xs text-muted">
            {l.label}: <span className="text-text">{typeof l.value === "boolean" ? (l.value ? "tak" : "nie") : String(l.value)}</span>
          </span>
        ))}
    </>
  );
}

/** Gość z kodem: plik przychodzi z nagłówkiem sesji i staje się adresem w pamięci karty. */
function useGuestMedia(url: string, session: string | undefined): string | undefined {
  const needs = Boolean(url && session && guestSession(session));
  const [blob, setBlob] = useState<{ url: string; src: string } | null>(null);
  useEffect(() => {
    if (!needs) return;
    let live = true;
    let made = "";
    fetch(url, { headers: guestHeaders(session!) })
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((found) => {
        if (!live) return;
        made = URL.createObjectURL(found);
        setBlob({ url, src: made });
      })
      .catch(() => undefined);
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [url, session, needs]);
  if (!needs) return url || undefined;
  return blob?.url === url ? blob.src : undefined;
}

function Media({ pageId, c, params, item, big = false }: { pageId: string; c: Component; params: Record<string, string>; item: CardItem; big?: boolean }) {
  const api_ = usePageApi();
  const src = useGuestMedia(item.media ? apiUrl(`${api_.base(pageId)}/components/${c.id}/media/${item.id}${paramsQuery(params)}`) : "", api_.session);
  if (!item.media) return null;
  const look = cn("w-full rounded-md bg-raised", big ? "max-h-[28rem] object-contain" : "aspect-video object-cover");
  return item.media.type === "video" ? (
    // eslint-disable-next-line jsx-a11y/media-has-caption
    <video src={src} controls preload="metadata" playsInline aria-label={item.title} className={look} />
  ) : (
    <img src={src} alt={item.title} loading="lazy" className={look} />
  );
}

function Tile(props: AppProps & { item: CardItem; big?: boolean }) {
  const { item, target, params, big } = props;
  const t = useT();
  const pages = usePageApi();
  const to = target ? pages.link(target, { ...params, [RECORD_PARAM]: item.id }) : undefined;
  return (
    <div className="xp-tile min-w-0 space-y-1.5 rounded-lg border border-border bg-surface p-2">
      {item.media &&
        (to && item.media.type === "image" ? (
          <Link to={to} aria-label={`${t("pages.open_record")}: ${item.title}`} className="block">
            <Media {...props} big={big} />
          </Link>
        ) : (
          <Media {...props} big={big} />
        ))}
      <CardTitle item={item} to={to} />
      <CardLines item={item} />
    </div>
  );
}

function Arrows({ name, back, forward, onBack, onForward, label }: { name: string; back: boolean; forward: boolean; onBack: () => void; onForward: () => void; label?: string }) {
  const t = useT();
  return (
    <div className="flex items-center justify-end gap-2 text-xs text-muted">
      {label && <span>{label}</span>}
      <Button variant="ghost" aria-label={`${t("pages.page_prev")}: ${name}`} disabled={!back} onClick={onBack}>
        <ChevronLeft size={16} aria-hidden />
      </Button>
      <Button variant="ghost" aria-label={`${t("pages.page_next")}: ${name}`} disabled={!forward} onClick={onForward}>
        <ChevronRight size={16} aria-hidden />
      </Button>
    </div>
  );
}

/** Lista doczytywana stronami: kolejne kafelki dochodzą, gdy widok zbliża się do końca wczytanych. */
function useGrowing(props: AppProps, first: CardItem[], total: number, column?: string) {
  const base = usePageApi().base(props.pageId);
  const [items, setItems] = useState(first);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => setItems(first), [first]);
  const more = async () => {
    if (busy || items.length >= total) return;
    setBusy(true);
    try {
      const next = await loadMore(base, props.c, props.params, items.length, column);
      setItems((all) => [...all, ...next.items.filter((n) => !all.some((a) => a.id === n.id))]);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return { items, more, busy, error };
}

function CategoryRow(props: AppProps & { row: Row }) {
  const { row } = props;
  const wide = useMediaQuery("(min-width: 1024px)");
  const medium = useMediaQuery("(min-width: 640px)");
  const per = wide ? 4 : medium ? 2 : 1;
  const { items, more, busy, error } = useGrowing(props, row.items, row.total, row.key);
  const [at, setAt] = useState(0);
  const start = Math.min(at, Math.max(0, items.length - 1));
  const forward = () => {
    if (start + per * 2 > items.length) void more();
    if (start + per < row.total) setAt(start + per);
  };
  return (
    <section aria-label={row.label} className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <h3 className="min-w-0 break-words text-sm font-semibold">{row.label}</h3>
        <Arrows name={row.label} back={start > 0} forward={start + per < row.total} onBack={() => setAt(Math.max(0, start - per))} onForward={forward} />
      </div>
      {error && <Alert>{error}</Alert>}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {items.slice(start, start + per).map((item) => (
          <Tile key={item.id} {...props} item={item} />
        ))}
      </div>
      <ProgressIndicator active={busy} />
    </section>
  );
}

function Rows(props: AppProps & { first: Row[]; categories: number; next: number }) {
  const t = useT();
  const { first, categories, pageId, c, params } = props;
  const base = usePageApi().base(pageId);
  const [state, setState] = useState({ rows: first, next: props.next });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setState({ rows: first, next: props.next }), [first, props.next]);
  const more = async () => {
    setBusy(true);
    try {
      const d = await api<{ rows: Row[]; next: number }>(`${base}/components/${c.id}/data${paramsQuery(params, { offset: String(state.next) })}`);
      setState((s) => ({ rows: [...s.rows, ...d.rows], next: d.next }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  if (state.rows.length === 0 && state.next >= categories) return <p className="text-sm text-muted">{t("pages.no_data")}</p>;
  return (
    <div className="space-y-4">
      {state.rows.map((row) => (
        <CategoryRow key={row.key} {...props} row={row} />
      ))}
      {error && <Alert>{error}</Alert>}
      {state.next < categories && (
        <Button busy={busy} onClick={() => void more()}>
          {t("pages.gallery.more_rows")}
        </Button>
      )}
    </div>
  );
}

function Slides(props: AppProps & { first: CardItem[]; total: number; label: string }) {
  const t = useT();
  const { first, total, c, label } = props;
  const { items, more, busy, error } = useGrowing(props, first, total);
  const [at, setAt] = useState(0);
  const [hover, setHover] = useState(false);
  const index = Math.min(at, Math.max(0, items.length - 1));
  const item = items[index];
  const go = (next: number) => {
    if (next + 2 >= items.length) void more();
    setAt((next + items.length) % Math.max(1, items.length));
  };
  const seconds = c.autoplay ?? 0;
  useEffect(() => {
    // film ogląda się w swoim tempie, a nad slajdem kursor wstrzymuje zmianę
    if (!seconds || hover || item?.media?.type === "video" || items.length < 2) return;
    const timer = window.setTimeout(() => go(index + 1), seconds * 1000);
    return () => window.clearTimeout(timer);
  });
  if (!item) return <p className="text-sm text-muted">{t("pages.no_data")}</p>;
  return (
    <div role="group" aria-label={label} className="space-y-1.5" onPointerEnter={() => setHover(true)} onPointerLeave={() => setHover(false)}>
      {error && <Alert>{error}</Alert>}
      <Tile key={item.id} {...props} item={item} big />
      <Arrows name={label} back={index > 0 || total <= items.length} forward={index + 1 < total || total <= items.length} onBack={() => go(index - 1)} onForward={() => go(index + 1)} label={t("pages.gallery.position", { n: index + 1, total })} />
      <ProgressIndicator active={busy} />
    </div>
  );
}

export function Gallery(props: AppProps & { label: string }) {
  const t = useT();
  const { pageId, c, params, version } = props;
  const [offset, setOffset] = useState(0);
  const key = JSON.stringify(params);
  useEffect(() => setOffset(0), [key]);
  const view = c.gallery_view ?? "grid";
  const { data, error, refreshing } = useData<GalleryData>(pageId, c.id, params, true, view === "grid" ? offset : 0, "", version);
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <ProgressIndicator active step={t("pages.loading")} />;
  const over = (body: ReactNode) => (
    <LoadingOver active={refreshing} step={t("pages.loading")}>
      {body}
    </LoadingOver>
  );
  if (data.rows) return over(<Rows {...props} first={data.rows} categories={data.categories ?? 0} next={data.next ?? 0} />);
  const items = data.items ?? [];
  const total = data.total ?? items.length;
  if (view === "slides") return over(<Slides {...props} first={items} total={total} />);
  if (items.length === 0) return over(<p className="text-sm text-muted">{t("pages.no_data")}</p>);
  return over(
    <div className="space-y-2">
      <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,12rem),1fr))] gap-3">
        {items.map((item) => (
          <Tile key={item.id} {...props} item={item} />
        ))}
      </div>
      {total > c.limit && <Arrows name={props.label} back={offset > 0} forward={offset + c.limit < total} onBack={() => setOffset(Math.max(0, offset - c.limit))} onForward={() => setOffset(offset + c.limit)} label={t("picker.range", { from: offset + 1, to: offset + items.length, total })} />}
    </div>,
  );
}
