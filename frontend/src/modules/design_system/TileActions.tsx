// SPDX-License-Identifier: LicenseRef-ABPM
import { Globe, Lock, Pencil, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button, LinkButton } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";

export interface TileActionsProps {
  /** podwidok edycji elementu, tam prowadzi ołówek */
  editTo: string;
  /** nazwa elementu w dostępnych nazwach przycisków („Edytuj: nazwa”, „Usuń: nazwa”) */
  name: string;
  /** żądanie usunięcia elementu */
  deletePath: string;
  /** tytuł i treść potwierdzenia usunięcia */
  deleteTitle: string;
  deleteMessage: string;
  /** element usunięty: lista odświeża zawartość */
  onDeleted: () => void | Promise<void>;
  /** odmowa serwera (np. element używany) wraca jako komunikat listy */
  onError: (message: string) => void;
  /** element z widocznością: kłódka albo globus przełącza prywatny i publiczny (`PATCH {path}/meta`) */
  sharing?: { visibility?: "private" | "public"; path: string; onChanged: () => void | Promise<void> };
  /** dodatkowe przyciski tego kafelka (np. ponowne wczytanie narzędzi MCP) */
  extra?: ReactNode;
}

/**
 * Akcje kafelka na każdej liście: ołówek (edycja) i kosz (usunięcie po potwierdzeniu).
 * Jedna kolejność i jeden wygląd na wszystkich listach, żeby element dało się otworzyć albo usunąć bez zgadywania.
 */
export function TileActions({ editTo, name, deletePath, deleteTitle, deleteMessage, onDeleted, onError, sharing, extra }: TileActionsProps) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const label = (key: "common.edit" | "common.delete") => `${t(key)}: ${name}`;
  const remove = async () => {
    setBusy(true);
    try {
      await api(deletePath, { method: "DELETE" });
      setOpen(false);
      await onDeleted();
    } catch (e) {
      setOpen(false);
      onError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const shared = sharing?.visibility === "public";
  const share = async () => {
    if (!sharing) return;
    try {
      await api(`${sharing.path}/meta`, { method: "PATCH", body: { visibility: shared ? "private" : "public" } });
      await sharing.onChanged();
    } catch (e) {
      onError(humanMessage(e));
    }
  };
  return (
    <span className="flex gap-1">
      <LinkButton to={editTo} variant="ghost" className="h-7 w-7 p-0" aria-label={label("common.edit")} title={label("common.edit")}>
        <Pencil size={14} aria-hidden />
      </LinkButton>
      <Button variant="ghost" className="h-7 w-7 p-0" aria-label={label("common.delete")} title={label("common.delete")} onClick={() => setOpen(true)}>
        <Trash2 size={14} aria-hidden />
      </Button>
      {sharing && (
        <Button variant="ghost" className="h-7 w-7 p-0" aria-label={`${t(shared ? "visibility.make_private" : "visibility.make_public")}: ${name}`} title={t(shared ? "visibility.public" : "visibility.private")} onClick={() => void share()}>
          {shared ? <Globe size={14} aria-hidden /> : <Lock size={14} aria-hidden />}
        </Button>
      )}
      {extra}
      <ConfirmDialog open={open} onOpenChange={(next) => !next && setOpen(false)} title={deleteTitle} message={deleteMessage} confirmLabel={t("common.delete")} busy={busy} onConfirm={remove} />
    </span>
  );
}
