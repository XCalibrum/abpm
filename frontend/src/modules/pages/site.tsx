// SPDX-License-Identifier: LicenseRef-ABPM
/** Klocki wizytówki (zwykłej strony WWW): menu, baner, kafle, pytania i stopka. Sama treść autora, bez danych. */
import { Check, Menu, Plus, X } from "lucide-react";
import { createContext, useContext, useState, type MouseEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { usePageApi } from "./pageApi";
import { PAGE_LINK, type Component, type SiteItem } from "./pagesApi";

export interface SiteContext {
  /** miejsce po prawej w menu (np. wybór języka dla gościa) */
  extra?: ReactNode;
}
export const SiteExtras = createContext<SiteContext>({});

interface Where {
  pageId: string;
  /** strony, które oglądający może otworzyć: id → nazwa */
  targets: Record<string, string>;
}

/** Przewija do sekcji z kotwicą. Bez zmiany adresu, żeby działało też w paczce i w podglądzie (ramka). */
function toAnchor(e: MouseEvent<HTMLElement>, anchor: string) {
  e.preventDefault();
  e.currentTarget.ownerDocument.getElementById(`xp-${anchor}`)?.scrollIntoView({ behavior: "smooth" });
}

/** Link pozycji: kotwica, strona XBPM albo adres. Bez celu (albo do strony niedostępnej) zostaje sam napis. */
export function SiteLink({ link, where, className, children, label }: { link: string; where: Where; className?: string; children: ReactNode; label?: string }) {
  const pages = usePageApi();
  if (link.startsWith("#"))
    return (
      <a href={`#xp-${link.slice(1)}`} onClick={(e) => toAnchor(e, link.slice(1))} className={className} aria-label={label}>
        {children}
      </a>
    );
  if (link.startsWith(PAGE_LINK)) {
    const id = link.slice(PAGE_LINK.length);
    if (id in where.targets || id === where.pageId)
      return (
        <Link to={pages.link(id, {})} className={className} aria-label={label}>
          {children}
        </Link>
      );
    return <span className={className}>{children}</span>;
  }
  // tylko te schematy, które przepuszcza serwer: kto ominąłby zapis, nie dostanie `javascript:`
  if (/^(https?:\/\/|mailto:|tel:)/.test(link))
    return (
      <a href={link} className={className} aria-label={label} {...(link.startsWith("http") ? { target: "_blank", rel: "noopener noreferrer" } : {})}>
        {children}
      </a>
    );
  return <span className={className}>{children}</span>;
}

const BUTTON = "xp-button inline-flex max-w-full items-center justify-center gap-2 break-words rounded-lg px-5 py-2.5 text-center text-sm font-semibold";
const PRIMARY = "bg-accent text-bg hover:opacity-90";
const SECONDARY = "border border-border bg-surface text-text hover:border-accent";

function useImage(pageId: string) {
  const pages = usePageApi();
  return (imageId: string) => pages.image(pageId, imageId);
}

/** Punkty z „ptaszkiem”. Puste (właśnie dodane w edytorze) się nie pokazują. */
function Points({ points, className }: { points: string[] | undefined; className?: string }) {
  const filled = (points ?? []).filter(Boolean);
  if (filled.length === 0) return null;
  return (
    <ul className={cn("text-sm text-muted", className)}>
      {filled.map((p, n) => (
        <li key={n} className="flex items-start gap-2">
          <Check size={14} aria-hidden className="mt-0.5 shrink-0 text-success" />
          <span className="min-w-0 break-words">{p}</span>
        </li>
      ))}
    </ul>
  );
}

function Navbar({ c, where }: { c: Component; where: Where }) {
  const t = useT();
  const image = useImage(where.pageId);
  const { extra } = useContext(SiteExtras);
  const [open, setOpen] = useState(false);
  const items = c.items ?? [];
  const links = items.filter((i) => !i.primary);
  const buttons = items.filter((i) => i.primary);
  return (
    <header className="xp-nav">
      <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2">
        <span className="flex min-w-0 items-center gap-2 text-lg font-bold">
          {c.image_id && <img src={image(c.image_id)} alt={c.title ? "" : t("pages.site.logo")} className="h-9 w-auto max-w-40 object-contain" />}
          <span className="break-words">{c.title}</span>
        </span>
        <span className="ml-auto flex items-center gap-2 lg:order-last lg:ml-0">
          {extra}
          {buttons.map((i) => (
            <SiteLink key={i.id} link={i.link} where={where} className={cn(BUTTON, PRIMARY, "hidden px-4 py-2 sm:inline-flex")}>
              {i.title}
            </SiteLink>
          ))}
          {items.length > 0 && (
            <button type="button" aria-expanded={open} aria-label={t("pages.site.menu")} onClick={() => setOpen(!open)} className="grid h-10 w-10 place-items-center rounded-lg border border-border lg:hidden">
              {open ? <X size={18} aria-hidden /> : <Menu size={18} aria-hidden />}
            </button>
          )}
        </span>
        {items.length > 0 && (
          // klawiatura i mysz trafiają w link, tu tylko zwijamy menu po wyborze
          // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions
          <nav onClick={(e) => (e.target as Element).closest("a") && setOpen(false)} aria-label={t("pages.menu")} className={cn("w-full lg:ml-auto lg:block lg:w-auto", open ? "block" : "hidden")}>
            <ul className="flex flex-col gap-1 lg:flex-row lg:flex-wrap lg:items-center lg:justify-end">
              {[...links, ...buttons].map((i) => (
                <li key={i.id} className={cn("min-w-0", i.primary && "sm:hidden")}>
                  <SiteLink link={i.link} where={where} className="xp-menu-link block break-words rounded-md px-3 py-2 text-sm font-medium text-muted hover:bg-raised hover:text-text">
                    {i.title}
                  </SiteLink>
                </li>
              ))}
            </ul>
          </nav>
        )}
      </div>
    </header>
  );
}

function Hero({ c, where }: { c: Component; where: Where }) {
  const image = useImage(where.pageId);
  const centered = c.align === "center";
  const items = c.items ?? [];
  const beside = !!c.image_id && !centered;
  return (
    <div className={cn("xp-hero grid items-center gap-8 py-2", beside && "lg:grid-cols-2", centered && "text-center")}>
      <div className={cn("min-w-0 space-y-5", centered && "mx-auto max-w-3xl")}>
        {c.eyebrow && (
          <p className="xp-eyebrow inline-flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-1 text-xs font-semibold">
            <span aria-hidden className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
            {c.eyebrow}
          </p>
        )}
        <h1 className="xp-hero-title break-words text-4xl font-bold leading-tight tracking-tight sm:text-6xl">
          {c.title}
          {c.accent && <span className="block text-accent">{c.accent}</span>}
        </h1>
        {c.text && (
          <div className={cn("max-w-xl text-lg text-muted", centered && "mx-auto")}>
            <Markdown text={c.text} />
          </div>
        )}
        {items.length > 0 && (
          <div className={cn("flex flex-wrap gap-3", centered && "justify-center")}>
            {items.map((i) => (
              <SiteLink key={i.id} link={i.link} where={where} className={cn(BUTTON, i.primary ? PRIMARY : SECONDARY)}>
                {i.title}
              </SiteLink>
            ))}
          </div>
        )}
        <Points points={c.points} className={cn("flex flex-wrap gap-x-6 gap-y-2", centered && "justify-center")} />
      </div>
      {c.image_id && <img src={image(c.image_id)} alt="" className={cn("h-auto max-h-[30rem] w-full min-w-0 object-contain", centered && "mx-auto max-w-3xl")} />}
    </div>
  );
}

const CARD_COLUMNS: Record<number, string> = {
  1: "grid-cols-1",
  2: "grid-cols-1 sm:grid-cols-2",
  3: "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3",
  4: "grid-cols-1 sm:grid-cols-2 lg:grid-cols-4",
};

function FeatureCard({ item, where }: { item: SiteItem; where: Where }) {
  const image = useImage(where.pageId);
  const picture = item.image_id ? <img src={image(item.image_id)} alt="" loading="lazy" className="aspect-video w-full rounded-lg border border-border object-cover" /> : null;
  return (
    <li className={cn("xp-feature relative flex min-w-0 flex-col gap-3 rounded-2xl border bg-surface p-5 text-text", item.primary ? "border-accent shadow-glow" : "border-border")}>
      {item.badge && <span className="absolute -top-2.5 right-4 rounded-full bg-accent px-2.5 py-0.5 text-xs font-semibold text-bg">{item.badge}</span>}
      {picture && item.link ? (
        <SiteLink link={item.link} where={where} className="block" label={item.title || item.link_label}>
          {picture}
        </SiteLink>
      ) : (
        picture
      )}
      {item.title && <h3 className="break-words text-base font-bold">{item.title}</h3>}
      {item.value && (
        <p className="flex flex-wrap items-baseline gap-x-2">
          <span className="text-4xl font-bold tracking-tight">{item.value}</span>
          <span className="text-sm text-muted">{item.unit}</span>
        </p>
      )}
      {item.text && (
        <div className="break-words text-sm text-muted">
          <Markdown text={item.text} />
        </div>
      )}
      <Points points={item.points} className="space-y-1.5" />
      {item.link && item.link_label && (
        <span className="mt-auto pt-2">
          <SiteLink link={item.link} where={where} className={cn(BUTTON, "w-full", item.primary ? PRIMARY : SECONDARY)}>
            {item.link_label}
          </SiteLink>
        </span>
      )}
    </li>
  );
}

function Faq({ c }: { c: Component }) {
  return (
    <div className="xp-faq max-w-3xl divide-y divide-border border-y border-border">
      {(c.items ?? []).map((i) => (
        <details key={i.id} className="group">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-3 font-semibold [&::-webkit-details-marker]:hidden">
            <span className="min-w-0 break-words">{i.title}</span>
            <Plus size={18} aria-hidden className="shrink-0 text-muted group-open:rotate-45" />
          </summary>
          <div className="pb-4 text-muted">
            <Markdown text={i.text} />
          </div>
        </details>
      ))}
    </div>
  );
}

function Footer({ c, where }: { c: Component; where: Where }) {
  const image = useImage(where.pageId);
  const groups = new Map<string, SiteItem[]>();
  for (const i of c.items ?? []) groups.set(i.group, [...(groups.get(i.group) ?? []), i]);
  return (
    <footer className="xp-footer space-y-8 text-sm">
      <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
        <div className="min-w-0 space-y-3">
          <p className="flex items-center gap-2 text-lg font-bold">
            {c.image_id && <img src={image(c.image_id)} alt="" className="h-9 w-auto max-w-40 object-contain" />}
            <span className="break-words">{c.title}</span>
          </p>
          {c.text && (
            <div className="break-words text-muted">
              <Markdown text={c.text} />
            </div>
          )}
        </div>
        {[...groups].map(([group, items]) => (
          <div key={group} className="min-w-0 space-y-2">
            {group && <p className="text-xs font-bold uppercase tracking-wide">{group}</p>}
            <ul className="space-y-1.5">
              {items.map((i) => (
                <li key={i.id} className="break-words">
                  <SiteLink link={i.link} where={where} className="text-muted hover:text-accent">
                    {i.title}
                  </SiteLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      {c.note && <p className="whitespace-pre-line border-t border-border pt-4 text-xs text-muted">{c.note}</p>}
    </footer>
  );
}

export function SiteBlock({ c, pageId, targets }: { c: Component } & Where) {
  const where = { pageId, targets };
  if (c.type === "navbar") return <Navbar c={c} where={where} />;
  if (c.type === "hero") return <Hero c={c} where={where} />;
  if (c.type === "faq") return <Faq c={c} />;
  if (c.type === "footer") return <Footer c={c} where={where} />;
  return (
    <div className="space-y-4">
      {c.title && <h3 className="text-lg font-bold">{c.title}</h3>}
      <ul className={cn("grid gap-5", CARD_COLUMNS[c.layout_columns] ?? CARD_COLUMNS[3])}>
        {(c.items ?? []).map((i) => (
          <FeatureCard key={i.id} item={i} where={where} />
        ))}
      </ul>
    </div>
  );
}
