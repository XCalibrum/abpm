// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { NavItem, Requirement } from "./nav";

/** Które pozycje menu mają zwinięte pozycje podrzędne (pamiętane w przeglądarce). */
const FOLDED_KEY = "abpm.sidebar.folded";

function readFolded(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(FOLDED_KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

interface Branch {
  item: NavItem;
  children: NavItem[];
}

/** Pozycje `nested` należą do ostatniej pozycji nadrzędnej przed nimi. Gdy do nadrzędnej brak uprawnień,
 * jej pozycje podrzędne stoją samodzielnie. */
function branches(items: NavItem[], allows: (p?: Requirement) => boolean): Branch[] {
  const tree: Branch[] = [];
  for (const item of items) {
    const parent = tree[tree.length - 1];
    if (item.nested && parent) parent.children.push(item);
    else tree.push({ item, children: [] });
  }
  return tree.flatMap(({ item, children }) => {
    const allowed = children.filter((c) => allows(c.permission));
    return allows(item.permission) ? [{ item, children: allowed }] : allowed.map((c) => ({ item: c, children: [] }));
  });
}

const under = (pathname: string, to: string) => pathname === to || pathname.startsWith(`${to}/`);

interface Props {
  items: NavItem[];
  /** menu zwinięte do samych ikon: bez strzałek, wszystkie pozycje widoczne */
  narrow: boolean;
  pathname: string;
  allows: (p?: Requirement) => boolean;
  openTasks: number;
}

export function NavItems({ items, narrow, pathname, allows, openTasks }: Props) {
  const t = useT();
  const [folded, setFolded] = useState(readFolded);
  const tree = branches(items, allows);
  // wejście na ekran podrzędny (link, „Wstecz”) rozwija gałąź, w której leży
  const activeParent = tree.find((b) => b.children.some((c) => under(pathname, c.to)))?.item.to;

  const save = (next: (now: string[]) => string[]) => {
    setFolded(() => {
      // z pamięci przeglądarki, bo każda grupa menu ma własny stan, a klucz jest wspólny
      const value = next(readFolded());
      try {
        localStorage.setItem(FOLDED_KEY, JSON.stringify(value));
      } catch {
        /* stan tylko na tę sesję */
      }
      return value;
    });
  };
  useEffect(() => {
    if (activeParent) save((now) => now.filter((x) => x !== activeParent));
  }, [activeParent, pathname]);

  const link = ({ to, labelKey, icon: Icon }: NavItem, extra?: string) => (
    <NavLink
      to={to}
      title={narrow ? t(labelKey) : undefined}
      className={({ isActive }) =>
        cn(
          "relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm",
          extra,
          isActive ? "bg-accent/10 font-medium text-accent" : "text-muted hover:bg-raised hover:text-text",
        )
      }
    >
      <Icon size={16} aria-hidden className="shrink-0" />
      <span className={cn(narrow && "sr-only")}>{t(labelKey)}</span>
      {to === "/tasks" && openTasks > 0 && (
        <span title={t("nav.tasks_open", { count: openTasks })} className={cn("ml-auto rounded-full bg-accent/15 px-1.5 text-[10px] font-semibold leading-4 text-accent", narrow && "absolute right-0.5 top-0.5 ml-0")}>
          <span className="sr-only">{t("nav.tasks_open", { count: openTasks })}</span>
          <span aria-hidden>{openTasks > 99 ? "99+" : openTasks}</span>
        </span>
      )}
    </NavLink>
  );

  return tree.map(({ item, children }) => {
    if (!children.length) return <li key={item.to}>{link(item)}</li>;
    const open = narrow || !folded.includes(item.to);
    const id = `nav-sub-${item.to.replace(/\W+/g, "-")}`;
    return (
      <li key={item.to}>
        <div className="relative">
          {/* zwinięta gałąź z otwartym ekranem w środku: nadrzędna pozycja pokazuje, gdzie jesteśmy */}
          {link(item, cn(!narrow && "pr-8", !open && item.to === activeParent && "!text-accent"))}
          {!narrow && (
            <button
              type="button"
              className="absolute inset-y-0 right-0 flex w-7 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-text"
              aria-label={t("nav.submenu", { name: t(item.labelKey) })}
              aria-expanded={open}
              aria-controls={id}
              onClick={() => save((now) => (open ? [...now, item.to] : now.filter((x) => x !== item.to)))}
            >
              <ChevronRight size={14} aria-hidden className={cn("transition-transform duration-200 motion-reduce:transition-none", open && "rotate-90")} />
            </button>
          )}
        </div>
        <div id={id} className={cn("grid transition-[grid-template-rows,opacity,visibility] duration-200 ease-out motion-reduce:transition-none", open ? "visible grid-rows-[1fr] opacity-100" : "invisible grid-rows-[0fr] opacity-0")}>
          <ul className={cn("min-h-0 space-y-0.5 overflow-hidden", !narrow && "ml-[18px] border-l border-border pl-1.5")}>
            {children.map((child, i) => (
              <li key={child.to} className={cn(i === 0 && "pt-0.5")}>{link(child)}</li>
            ))}
          </ul>
        </div>
      </li>
    );
  });
}
