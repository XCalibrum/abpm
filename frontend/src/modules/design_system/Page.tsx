// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useInRouterContext, useLocation } from "react-router-dom";
import { api } from "@/shared/api";
import { cn } from "@/shared/cn";
import { CommentsPanel, CommentsToggle, saveCommentsOpen, savedCommentsOpen, type CommentItem, type CommentTarget } from "./Comments";
import { HeaderLettersSlot, HeaderPagerSlot } from "./HeaderPager";
import { PageHeader, type Crumb } from "./PageHeader";

/** Stan stanu nawigacji ustawiany przez przewodnik: kolumna komentarzy ma być widoczna po przejściu do kroku. */
function useShowCommentsHint(): boolean {
  const inRouter = useInRouterContext();
  // eslint-disable-next-line react-hooks/rules-of-hooks -- warunek zależy od drzewa, a nie od renderu
  const state = inRouter ? (useLocation().state as { showComments?: boolean } | null) : null;
  return Boolean(state?.showComments);
}

/** Ikona komentarzy w nagłówku i kolumna z nimi po prawej (trzecia kolumna obok treści). */
function useComments(target: CommentTarget | undefined) {
  const hint = useShowCommentsHint();
  const [open, setOpen] = useState(() => hint || savedCommentsOpen());
  const [count, setCount] = useState<number | null>(null);
  const key = target ? `${target.kind}/${target.id}` : "";
  useEffect(() => {
    if (hint) setOpen(true);
  }, [hint, key]);
  useEffect(() => {
    if (!target || open) return;
    let alive = true;
    api<CommentItem[]>(`/comments/${target.kind}/${target.id}`).then(
      (rows) => alive && setCount(rows.length),
      () => undefined,
    );
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- target zmienia się razem z `key`
  }, [key, open]);
  const toggle = () => {
    saveCommentsOpen(!open);
    setOpen(!open);
  };
  return { open, toggle, count, setCount };
}

/** Miejsce w nagłówku, które pojawia się dopiero, gdy coś do niego trafia. */
function useHeaderSlot() {
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [users, setUsers] = useState(0);
  const register = useCallback(() => {
    setUsers((n) => n + 1);
    return () => setUsers((n) => n - 1);
  }, []);
  const value = useMemo(() => ({ slot, register }), [slot, register]);
  return { value, mount: users > 0 ? setSlot : undefined };
}

/**
 * Szkielet każdego ekranu: pełna szerokość okna, nagłówek z akcjami w prawym górnym rogu,
 * treść jako karty (`Card`) albo siatka kafelków (`TileGrid`).
 */
export function Page({ title, crumbs, actions, children, className, comments }: { title: string; crumbs?: Crumb[]; actions?: ReactNode; children: ReactNode; className?: string; /** element z komentarzami: ikona w nagłówku i kolumna po prawej (ekrany edycji elementu) */ comments?: CommentTarget }) {
  const c = useComments(comments);
  const pager = useHeaderSlot();
  const letters = useHeaderSlot();
  const header = comments ? (
    <>
      <CommentsToggle open={c.open} onToggle={c.toggle} count={c.count} />
      {actions}
    </>
  ) : (
    actions
  );
  return (
    <section className={cn("w-full", className)}>
      <PageHeader title={title} crumbs={crumbs} actions={header} pagerSlot={pager.mount} lettersSlot={letters.mount} />
      <HeaderPagerSlot.Provider value={pager.value}>
      <HeaderLettersSlot.Provider value={letters.value}>
      {comments && c.open ? (
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
          <div className="min-w-0 flex-1 space-y-4">{children}</div>
          <CommentsPanel target={comments} onClose={c.toggle} onCount={c.setCount} />
        </div>
      ) : (
        <div className="space-y-4">{children}</div>
      )}
      </HeaderLettersSlot.Provider>
      </HeaderPagerSlot.Provider>
    </section>
  );
}

/** Siatka kart ekranu szczegółów: dwie kolumny na szerokim ekranie, karty w rzędzie równej wysokości. */
export function CardGrid({ children }: { children: ReactNode }) {
  return <div className="grid gap-4 lg:grid-cols-2">{children}</div>;
}

/** Komunikat błędu ekranu (nad kartami). */
export function Alert({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}
