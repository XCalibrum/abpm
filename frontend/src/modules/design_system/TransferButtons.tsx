// SPDX-License-Identifier: LicenseRef-ABPM
import * as Dialog from "@radix-ui/react-dialog";
import { Download } from "lucide-react";
import { useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { FileImportButton } from "./FileImportButton";
import { useReadOnly } from "./readOnly";
import { Segmented } from "./Segmented";
import { Switch } from "./Switch";
import { ModalLayer } from "./modalLayer";

export type TransferKind = "skill" | "knowledge" | "agent" | "process" | "service" | "mcp" | "credential";

const PROVIDER_LABELS: Record<string, string> = { "claude-cli": "Claude Code", "copilot-cli": "GitHub Copilot", "cursor-cli": "Cursor", "openai-compatible": "AGENTS.md" };

/** Pobranie elementu jako plik JSON (`abpm.<rodzaj>/1`) z komentarzami albo bez. Agenta można też pobrać
 *  w formacie dostawcy (ZIP z agentem i skillami dla narzędzia, które go uruchomi). */
export function ExportLink({ kind, id, name, runtime }: { kind: TransferKind; id: string; name: string; runtime?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [format, setFormat] = useState<"xbpm" | "provider">("xbpm");
  const [withComments, setWithComments] = useState(false);
  const provider = PROVIDER_LABELS[runtime ?? "claude-cli"] ?? "Claude Code";
  const asProvider = kind === "agent" && format === "provider";
  const readOnly = useReadOnly();
  const href = asProvider ? `/api/transfer/agent/${id}/export/provider` : `/api/transfer/${kind}/${id}/export${withComments ? "?comments=true" : ""}`;
  // eksport wymaga na serwerze tego samego uprawnienia co zmiana
  if (readOnly) return null;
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
            <Dialog.Content aria-describedby={undefined} className="fixed left-1/2 top-[20vh] z-50 w-[min(400px,92vw)] -translate-x-1/2 rounded-xl border border-border bg-surface p-5 shadow-glow">
              <Dialog.Title className="mb-4 text-sm font-semibold">{t("transfer.export")}</Dialog.Title>
              <div className="mb-5 flex flex-col gap-3">
                {kind === "agent" && (
                  <Segmented
                    label={t("transfer.format")}
                    value={format}
                    onChange={setFormat}
                    options={[
                      { value: "xbpm", label: "XBPM" },
                      { value: "provider", label: provider },
                    ]}
                  />
                )}
                {!asProvider && <Switch checked={withComments} onChange={setWithComments} label={t("transfer.with_comments")} />}
              </div>
              <div className="flex justify-end gap-2">
                <Dialog.Close asChild>
                  <Button variant="ghost">{t("common.cancel")}</Button>
                </Dialog.Close>
                <a
                  href={href}
                  download={asProvider ? "" : `${name || kind}.json`}
                  onClick={() => setOpen(false)}
                  className="inline-flex items-center justify-center gap-2 rounded-md border border-accent bg-accent px-3 py-1.5 text-sm font-medium text-white hover:bg-accent/90"
                >
                  <Download size={14} aria-hidden />
                  {t("transfer.download")}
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
