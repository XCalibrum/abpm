// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronsLeft, ChevronsRight, Menu, X } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { NavLink, Outlet, useLocation, useNavigationType } from "react-router-dom";
import { GuideColumn } from "@/modules/guides";
import { api } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { useAccess } from "./access";
import { Logo, LogoMark } from "./Logo";
import { CompanyLogo } from "./CompanyLogo";
import { NAV_GROUPS } from "./nav";
import { NoAccess } from "./NoAccess";
import { PresentOctopus } from "./PresentOctopus";
import { SaveOctopus } from "./SaveOctopus";
import { UserMenu } from "./UserMenu";

/** Od tej szerokości menu stoi obok treści; poniżej jest szufladą (wtedy jedyny pasek u góry: menu + logo). */
const WIDE_QUERY = "(min-width: 768px)";
const NAV_ID = "app-nav";
const COLLAPSE_KEY = "abpm.sidebar.collapsed";

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

const TASKS_POLL_MS = 5000;

/** Liczba otwartych zadań (znacznik przy „Zadania”): odświeżana cyklicznie i po każdej zmianie ekranu. */
function useOpenTasks(refreshKey: string): { open: number; unread: number } {
  const [count, setCount] = useState({ open: 0, unread: 0 });
  useEffect(() => {
    let stop = false;
    const load = () =>
      Promise.all([
        api<{ items: unknown[] }>("/tasks").then((r) => r.items.length, () => 0),
        api<{ unread?: number }>("/results?unread=true&limit=1").then((r) => r.unread ?? 0, () => 0),
      ]).then(([open, unread]) => !stop && setCount({ open, unread }));
    void load();
    const timer = setInterval(() => void load(), TASKS_POLL_MS);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [refreshKey]);
  return count;
}

export function AppShell() {
  const t = useT();
  const { allows, canOpen } = useAccess();
  const mainRef = useRef<HTMLElement>(null);
  const navType = useNavigationType();
  const here = useLocation();
  const scrolls = useRef(new Map<string, number>());
  // nowy ekran zaczyna od góry, a „Wstecz” przeglądarki wraca do miejsca, w którym zostawiliśmy poprzedni
  useEffect(() => {
    const el = mainRef.current;
    const key = here.key;
    const saved = scrolls.current;
    el?.scrollTo?.({ top: navType === "POP" ? (saved.get(key) ?? 0) : 0 });
    return () => {
      saved.set(key, el?.scrollTop ?? 0);
    };
  }, [here.key, navType]);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const wide = useMediaQuery(WIDE_QUERY);
  const [drawer, setDrawer] = useState(false);
  const burgerRef = useRef<HTMLButtonElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const { open: openTasks, unread: unreadResults } = useOpenTasks(pathname);

  const closeDrawer = (restoreFocus = false) => {
    setDrawer(false);
    if (restoreFocus) burgerRef.current?.focus();
  };
  useEffect(() => setDrawer(false), [pathname, wide]);
  useEffect(() => {
    if (drawer) navRef.current?.querySelector<HTMLElement>("a, button")?.focus();
  }, [drawer]);

  /** Escape zamyka szufladę; Tab krąży wewnątrz menu, dopóki jest otwarte. */
  const onDrawerKey = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      closeDrawer(true);
      return;
    }
    if (e.key !== "Tab") return;
    const items = Array.from(navRef.current?.querySelectorAll<HTMLElement>("a[href], button:not([disabled])") ?? []);
    const first = items[0];
    const last = items[items.length - 1];
    if (!first || !last) return;
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  const toggleCollapsed = () => {
    setCollapsed((c) => {
      try {
        localStorage.setItem(COLLAPSE_KEY, c ? "0" : "1");
      } catch {
        /* stan menu tylko na tę sesję */
      }
      return !c;
    });
  };
  const narrow = wide && collapsed;

  return (
    <div className="flex h-full flex-col">
      {!wide && (
        <div className="flex h-11 shrink-0 items-center gap-1 border-b border-border bg-surface px-2">
          <button
            ref={burgerRef}
            type="button"
            className="rounded p-1.5 text-muted hover:bg-raised hover:text-text"
            aria-label={drawer ? t("nav.close_menu") : t("nav.open_menu")}
            aria-expanded={drawer}
            aria-controls={NAV_ID}
            onClick={() => setDrawer((o) => !o)}
          >
            {drawer ? <X size={18} aria-hidden /> : <Menu size={18} aria-hidden />}
          </button>
          <Logo name={t("app.name")} />
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        {(wide || drawer) && (
          <nav
            id={NAV_ID}
            ref={navRef}
            aria-label={t("nav.menu")}
            onKeyDown={wide ? undefined : onDrawerKey}
            className={cn(
              "flex flex-col border-r border-border bg-surface",
              wide ? cn("shrink-0 transition-[width]", collapsed ? "w-12" : "w-56") : "fixed bottom-0 left-0 top-11 z-40 w-64 max-w-[85vw] overflow-y-auto overflow-x-hidden shadow-xl",
            )}
          >
            {wide && <div className={cn("flex h-12 shrink-0 items-center", narrow ? "justify-center" : "px-3")}>{narrow ? <LogoMark size={24} /> : <Logo name={t("app.name")} />}</div>}
            {wide && !narrow && <CompanyLogo height={32} className="mx-3 mb-1 self-start" />}
            <ul className="flex-1 space-y-1 p-1.5">
              {NAV_GROUPS.filter((g) => g.items.some((item) => allows(item.permission))).map(({ labelKey, items }, index) => (
                <li key={labelKey || `group-${index}`} className={cn(index > 0 && "border-t border-border pt-1.5")}>
                  {labelKey && (
                    <h2 className={cn("px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wide text-muted", narrow && "sr-only")}>{t(labelKey)}</h2>
                  )}
                  <ul className="space-y-0.5">
                    {items.filter((item) => allows(item.permission)).map(({ to, labelKey: itemLabel, icon: Icon }) => (
                      <li key={to}>
                        <NavLink
                          to={to}
                          title={narrow ? t(itemLabel) : undefined}
                          className={({ isActive }) =>
                            cn(
                              "relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm",
                              isActive ? "bg-accent/10 font-medium text-accent" : "text-muted hover:bg-raised hover:text-text",
                            )
                          }
                        >
                          <Icon size={16} aria-hidden className="shrink-0" />
                          <span className={cn(narrow && "sr-only")}>{t(itemLabel)}</span>
                          {to === "/tasks" && unreadResults > 0 && (
                            <span title={t("nav.results_unread", { count: unreadResults })} className={cn("ml-auto rounded-full bg-accent px-1.5 text-[10px] font-semibold leading-4 text-white", narrow && "absolute bottom-0.5 right-0.5 ml-0")}>
                              <span className="sr-only">{t("nav.results_unread", { count: unreadResults })}</span>
                              <span aria-hidden>{unreadResults > 99 ? "99+" : unreadResults}</span>
                            </span>
                          )}
                          {to === "/tasks" && openTasks > 0 && (
                            <span title={t("nav.tasks_open", { count: openTasks })} className={cn("ml-auto rounded-full bg-accent/15 px-1.5 text-[10px] font-semibold leading-4 text-accent", narrow && "absolute right-0.5 top-0.5 ml-0")}>
                              <span className="sr-only">{t("nav.tasks_open", { count: openTasks })}</span>
                              <span aria-hidden>{openTasks > 99 ? "99+" : openTasks}</span>
                            </span>
                          )}
                        </NavLink>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
            <div className={cn("flex shrink-0 items-center gap-1 border-t border-border p-1.5", narrow ? "flex-col" : "justify-between")}>
              <UserMenu compact={narrow} />
              {wide && (
                <button
                  type="button"
                  className="rounded p-1.5 text-muted hover:bg-raised hover:text-text"
                  aria-label={collapsed ? t("nav.expand") : t("nav.collapse")}
                  onClick={toggleCollapsed}
                >
                  {collapsed ? <ChevronsRight size={16} aria-hidden /> : <ChevronsLeft size={16} aria-hidden />}
                </button>
              )}
            </div>
          </nav>
        )}
        <main ref={mainRef} className="min-w-0 flex-1 overflow-y-auto overflow-x-hidden p-4 md:p-6">
          {canOpen(pathname) ? <Outlet /> : <NoAccess />}
        </main>
        <GuideColumn />
      </div>
      <PresentOctopus lifted={wide} />
      <SaveOctopus lifted={wide} />
    </div>
  );
}
