// SPDX-License-Identifier: LicenseRef-ABPM
/** Menu szybkich akcji na widoku rekordu: ikona błyskawicy rozwija listę akcji, wybór od razu uruchamia proces. */
import { ChevronDown, Loader2, Zap } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Alert } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import { quickIcon, type QuickMenuItem } from "./quickActions";

export function QuickActionsMenu({ objectId, recordId }: { objectId: string; recordId: string }) {
  const t = useT();
  const navigate = useNavigate();
  const [items, setItems] = useState<QuickMenuItem[]>([]);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const base = `/objects/${objectId}/records/${recordId}/quick-actions`;

  useEffect(() => {
    let live = true;
    api<{ items: QuickMenuItem[] }>(base).then(
      (r) => live && setItems(r.items),
      // menu jest dodatkiem: brak akcji albo błąd odczytu nie przeszkadza w edycji rekordu
      () => live && setItems([]),
    );
    return () => {
      live = false;
    };
  }, [base]);

  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("pointerdown", close);
    // pierwsza pozycja dostaje fokus, strzałki przechodzą dalej
    ref.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();
    return () => window.removeEventListener("pointerdown", close);
  }, [open]);

  if (!items.length) return null;

  const run = async (item: QuickMenuItem) => {
    setBusy(item.id);
    setError(null);
    try {
      const started = await api<{ run_id: string }>(`${base}/${item.id}/run`, { method: "POST" });
      navigate(`/runs/${started.run_id}`);
    } catch (e) {
      setError(`${item.label}: ${humanMessage(e)}`);
      setBusy(null);
      setOpen(false);
    }
  };

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      setOpen(false);
      button.current?.focus();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const all = [...(ref.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])];
    const at = all.indexOf(document.activeElement as HTMLButtonElement);
    all[(at + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]?.focus();
  };

  return (
    <div ref={ref} className="relative">
      <button
        ref={button}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => {
          setError(null);
          setOpen((o) => !o);
        }}
        className="inline-flex items-center gap-1.5 rounded-md border border-accent/50 bg-accent/10 px-2.5 py-1.5 text-sm font-medium text-accent transition-colors hover:bg-accent/20"
      >
        {busy ? <Loader2 size={15} aria-hidden className="animate-spin" /> : <Zap size={15} aria-hidden className="fill-current" />}
        {t("quick.menu")}
        <ChevronDown size={14} aria-hidden className={open ? "rotate-180" : undefined} />
      </button>
      {open && (
        <div role="menu" tabIndex={-1} aria-label={t("quick.menu")} onKeyDown={onKey} className="absolute right-0 top-full z-30 mt-1.5 w-80 max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-border bg-surface p-1.5 shadow-xl">
          {items.map((item) => {
            const Icon = quickIcon(item.icon);
            return (
              <button
                key={item.id}
                type="button"
                role="menuitem"
                disabled={!!busy}
                onClick={() => void run(item)}
                className="flex w-full items-start gap-3 rounded-lg px-2.5 py-2 text-left outline-none hover:bg-raised focus-visible:bg-raised disabled:opacity-60"
              >
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent/15 text-accent">
                  <Icon size={16} aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium"><LocalizedText refKey={`objaction:${item.id}:label`} fallback={item.label} /></span>
                  {item.description && <span className="line-clamp-2 block text-xs text-muted"><LocalizedText refKey={`objaction:${item.id}:description`} fallback={item.description} /></span>}
                </span>
              </button>
            );
          })}
        </div>
      )}
      {error && (
        <div className="absolute right-0 top-full z-30 mt-1.5 w-80 max-w-[calc(100vw-2rem)]">
          <Alert>{error}</Alert>
        </div>
      )}
    </div>
  );
}
