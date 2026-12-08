// SPDX-License-Identifier: LicenseRef-ABPM
import * as Dialog from "@radix-ui/react-dialog";
import { X, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { useT } from "@/shared/i18n";
import { ModalLayer } from "./modalLayer";

/**
 * Okno podglądu (tylko do odczytu) — gdy trzeba zajrzeć do czegoś bez opuszczania bieżącej edycji
 * (np. agent z ustawień kroku procesu). Formularze edycji zostają podwidokami. Akcje w nagłówku, Esc zamyka.
 */
export function Modal({ open, onOpenChange, title, actions, children, icon: Icon, kicker }: { open: boolean; onOpenChange: (open: boolean) => void; title: string; actions?: ReactNode; children: ReactNode; /** ikona rodzaju (np. typ pola) przed tytułem */ icon?: LucideIcon; /** rodzaj nad tytułem, np. „Wybór jednej opcji” */ kicker?: string }) {
  const t = useT();
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <ModalLayer>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60 animate-fade-in" />
          <Dialog.Content
            aria-describedby={undefined}
            className="fixed left-1/2 top-[6vh] z-50 flex max-h-[88vh] w-[min(960px,94vw)] -translate-x-1/2 flex-col overflow-hidden rounded-xl border border-border bg-surface shadow-glow animate-fade-in"
          >
            <div className="flex items-center gap-2 border-b border-border px-5 py-3">
              {Icon && <Icon size={20} aria-hidden className="shrink-0 text-accent" />}
              <div className="min-w-0 flex-1">
                {kicker && <p className="truncate text-[11px] font-semibold uppercase tracking-wide text-muted">{kicker}</p>}
                <Dialog.Title className="truncate text-base font-semibold">{title}</Dialog.Title>
              </div>
              {actions}
              <Dialog.Close aria-label={t("common.close")} className="grid h-8 w-8 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
                <X size={16} aria-hidden />
              </Dialog.Close>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden p-5">{children}</div>
          </Dialog.Content>
        </ModalLayer>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
