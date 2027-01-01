// SPDX-License-Identifier: LicenseRef-ABPM
import { Pencil, Trash2 } from "lucide-react";
import { useContext, useLayoutEffect, useState, type ReactNode } from "react";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button, LinkButton } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";
import { MainActionContext } from "./mainAction";
import { ShareButton, shareKindOf } from "./ShareDialog";
import { useReadOnly } from "./readOnly";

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
  /** element z widocznością: kłódka albo globus otwiera okno udostępniania (`/sharing/{rodzaj}/{id}`), rodzaj wynika ze `path` */
  sharing?: { visibility?: "private" | "public"; path: string; onChanged: () => void | Promise<void> };
  /** dodatkowe przyciski tego kafelka (np. ponowne wczytanie narzędzi MCP) */
  extra?: ReactNode;
  /** tylko oglądanie i uruchamianie: bez ołówka i kosza */
  readOnly?: boolean;
  /** bez kosza: element usuwa coś innego (np. usługę „Rekord zewnętrzny” jej obiekt) */
  undeletable?: boolean;
}

/**
 * Akcje kafelka na każdej liście: ołówek (edycja) i kosz (usunięcie po potwierdzeniu).
 * Gdy edycja jest główną akcją kafelka (przycisk „Edytuj” na dole), ołówka u góry nie ma.
 * Jedna kolejność i jeden wygląd na wszystkich listach, żeby element dało się otworzyć albo usunąć bez zgadywania.
 */
export function TileActions({ editTo, name, deletePath, deleteTitle, deleteMessage, onDeleted, onError, sharing, extra, readOnly: viewOnly, undeletable = false }: TileActionsProps) {
  const readOnly = useReadOnly() || viewOnly;
  const t = useT();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const main = useContext(MainActionContext);
  const register = main?.register;
  useLayoutEffect(() => {
    if (!readOnly) register?.(editTo, name);
  }, [register, readOnly, editTo, name]);
  const pencil = !main || (main.own && main.to !== editTo);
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
  const shareKind = sharing ? shareKindOf(sharing.path) : null;
  return (
    <span className="flex gap-1">
      {!readOnly && (
        <>
          {pencil && (
            <LinkButton to={editTo} variant="ghost" className="h-7 w-7 p-0" aria-label={label("common.edit")} title={label("common.edit")}>
              <Pencil size={14} aria-hidden />
            </LinkButton>
          )}
          {!undeletable && (
            <Button variant="ghost" className="h-7 w-7 p-0" aria-label={label("common.delete")} title={label("common.delete")} onClick={() => setOpen(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          )}
        </>
      )}
      {sharing && shareKind && <ShareButton kind={shareKind} id={sharing.path.split("/").pop() ?? ""} name={name} visibility={sharing.visibility} onChanged={sharing.onChanged} />}
      {extra}
      <ConfirmDialog open={open} onOpenChange={(next) => !next && setOpen(false)} title={deleteTitle} message={deleteMessage} confirmLabel={t("common.delete")} busy={busy} onConfirm={remove} />
    </span>
  );
}
