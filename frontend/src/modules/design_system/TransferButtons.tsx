// SPDX-License-Identifier: LicenseRef-ABPM
import { Download } from "lucide-react";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { FileImportButton } from "./FileImportButton";

export type TransferKind = "skill" | "knowledge" | "agent" | "process" | "service" | "mcp" | "credential";

/** Pobranie elementu jako plik JSON (`abpm.<rodzaj>/1`); odwołania do innych elementów są w pliku po nazwach. */
export function ExportLink({ kind, id, name }: { kind: TransferKind; id: string; name: string }) {
  const t = useT();
  return (
    <a href={`/api/transfer/${kind}/${id}/export`} download={`${name || kind}.json`} className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
      <Download size={14} aria-hidden />
      {t("transfer.export")}
    </a>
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
