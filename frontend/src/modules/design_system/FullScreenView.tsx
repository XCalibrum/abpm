// SPDX-License-Identifier: LicenseRef-ABPM
import * as Dialog from "@radix-ui/react-dialog";
import { ArrowLeft, ChevronRight } from "lucide-react";
import { Fragment, type ReactNode } from "react";
import { useT } from "@/shared/i18n";
import { ModalLayer } from "./modalLayer";

/**
 * Podwidok na cały ekran z breadcrumbem, otwierany bez zmiany adresu (np. wybór źródła z formularza kroku):
 * niezapisane zmiany pod spodem zostają, a podwidok leży nad każdym otwartym oknem. Esc i „Wróć” zamykają.
 * Ostatni element ścieżki jest tytułem podwidoku.
 */
export function FullScreenView({ open, onOpenChange, crumbs, actions, children }: { open: boolean; onOpenChange: (open: boolean) => void; crumbs: string[]; actions?: ReactNode; children: ReactNode }) {
  const t = useT();
  const title = crumbs[crumbs.length - 1] ?? "";
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <ModalLayer>
          <Dialog.Content aria-describedby={undefined} className="fixed inset-0 z-50 flex flex-col bg-bg animate-fade-in">
            <header className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-2.5">
              <Dialog.Close aria-label={t("common.back")} className="grid h-8 w-8 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
                <ArrowLeft size={16} aria-hidden />
              </Dialog.Close>
              <nav aria-label={t("common.breadcrumb")} className="flex min-w-0 flex-1 flex-wrap items-center gap-1 text-sm text-muted">
                {crumbs.slice(0, -1).map((c, i) => (
                  <Fragment key={i}>
                    <span className="truncate">{c}</span>
                    <ChevronRight size={14} aria-hidden className="shrink-0" />
                  </Fragment>
                ))}
                <Dialog.Title className="truncate font-semibold text-text">{title}</Dialog.Title>
              </nav>
              {actions}
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden p-4">{children}</div>
          </Dialog.Content>
        </ModalLayer>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
