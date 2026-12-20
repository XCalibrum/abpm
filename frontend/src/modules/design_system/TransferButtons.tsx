// SPDX-License-Identifier: LicenseRef-ABPM
import * as Dialog from "@radix-ui/react-dialog";
import { Download } from "lucide-react";
import { useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { FileImportButton } from "./FileImportButton";
import { ModalLayer } from "./modalLayer";

export type TransferKind = "skill" | "knowledge" | "agent" | "process" | "service" | "mcp" | "credential";

/** Pobranie elementu jako plik JSON (`abpm.<rodzaj>/1`); odwołania do innych elementów są w pliku po nazwach.
 *  Przed pobraniem pytamy, czy dołączyć komentarze elementu (importujący dostanie je razem z elementem). */
const PROVIDER_LABELS: Record<string, string> = { "claude-cli": "Claude Code", "copilot-cli": "GitHub Copilot", "cursor-cli": "Cursor", "openai-compatible": "AGENTS.md" };

export function ExportLink({ kind, id, name, runtime }: { kind: TransferKind; id: string; name: string; runtime?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const file = `${name || kind}.json`;
  const link = "inline-flex items-center justify-center gap-2 rounded-md border border-border px-3 py-1.5 text-sm font-medium hover:bg-raised";
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
        <Download size={14} aria-hidden />
        {t("transfer.export")}
      </button>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <ModalLayer>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60" />
            <Dialog.Content className="fixed left-1/2 top-[20vh] z-50 w-[min(440px,92vw)] -translate-x-1/2 rounded-xl border border-border bg-surface p-5 shadow-glow">
              <Dialog.Title className="mb-2 text-sm font-semibold">{t("transfer.export_title")}</Dialog.Title>
              <Dialog.Description className="mb-4 text-sm text-muted">{t("transfer.export_comments_ask")}</Dialog.Description>
              {kind === "agent" && (
                <div className="mb-4 rounded-md border border-border p-3">
                  <div className="mb-2 text-sm text-muted">{t("transfer.export_provider_ask")}</div>
                  <a href={`/api/transfer/agent/${id}/export/provider`} download onClick={() => setOpen(false)} className={link}>
                    {t("transfer.export_provider", { provider: PROVIDER_LABELS[runtime ?? "claude-cli"] ?? "Claude Code" })}
                  </a>
                </div>
              )}
              <div className="flex flex-wrap justify-end gap-2">
                <Dialog.Close asChild>
                  <Button variant="ghost">{t("common.cancel")}</Button>
                </Dialog.Close>
                <a href={`/api/transfer/${kind}/${id}/export`} download={file} onClick={() => setOpen(false)} className={link}>
                  {t("transfer.export_plain")}
                </a>
                <a href={`/api/transfer/${kind}/${id}/export?comments=true`} download={file} onClick={() => setOpen(false)} className={cn(link, "border-accent bg-accent text-white hover:bg-accent/90")}>
                  {t("transfer.export_with_comments")}
                </a>
              </div>
            </Dialog.Content>
          </ModalLayer>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}

/** Wybór pliku JSON i utworzenie z niego nowego elementu; błąd (np. brakujący skill) trafia do `onError`. */
export function ImportButton({ kind, onImported, onError }: { kind: TransferKind; onImported: (created: { id: string; name: string }) => void; onError: (message: string) => void }) {
  const t = useT();
  return (
    <FileImportButton
      onLoad={(data) =>
        api<{ id: string; name: string }>(`/transfer/${kind}/import`, { method: "POST", body: data }).then(onImported, (e: unknown) => onError(humanMessage(e)))
      }
      onError={(key) => onError(t(key))}
    >
      {t("transfer.import")}
    </FileImportButton>
  );
}
