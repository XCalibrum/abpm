// SPDX-License-Identifier: LicenseRef-ABPM
import * as Dialog from "@radix-ui/react-dialog";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { ModalLayer } from "./modalLayer";

export interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  message: string;
  confirmLabel: string;
  onConfirm: () => void | Promise<void>;
  busy?: boolean;
}

/** Potwierdzenie operacji nieodwracalnej (np. usunięcie). */
export function ConfirmDialog({ open, onOpenChange, title, message, confirmLabel, onConfirm, busy }: ConfirmDialogProps) {
  const t = useT();
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
<ModalLayer>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60" />
        <Dialog.Content className="fixed left-1/2 top-[20vh] z-50 w-[min(420px,92vw)] -translate-x-1/2 rounded-xl border border-border bg-surface p-5 shadow-glow">
          <Dialog.Title className="mb-2 text-sm font-semibold">{title}</Dialog.Title>
          <Dialog.Description className="mb-4 text-sm text-muted">{message}</Dialog.Description>
          <div className="flex justify-end gap-2">
            <Dialog.Close asChild>
              <Button variant="ghost">{t("common.cancel")}</Button>
            </Dialog.Close>
            <Button variant="danger" busy={busy} onClick={() => void onConfirm()}>
              {confirmLabel}
            </Button>
          </div>
        </Dialog.Content>
      </ModalLayer>
</Dialog.Portal>
    </Dialog.Root>
  );
}
