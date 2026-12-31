// SPDX-License-Identifier: LicenseRef-ABPM
import { useMemo } from "react";
import { PickerDialog, type PickerSource } from "@/modules/design_system/PickerField";
import { useT } from "@/shared/i18n";
import { splitPrompt } from "./ChatPage";
import type { ConversationSummary } from "./chatApi";

type Entry = ConversationSummary & { preview: string };

/** Okno z wcześniejszymi rozmowami przy tym samym elemencie co `conversationId` (szukanie i strony). */
export function ConversationHistory({ conversationId, onPick, onClose }: { conversationId: string; onPick: (id: string) => void; onClose: () => void }) {
  const t = useT();
  const source = useMemo<PickerSource<Entry>>(() => ({ path: `/conversations/${conversationId}/history`, toItem: (c) => ({ id: c.id, label: c.title }) }), [conversationId]);
  return (
    <PickerDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={t("assistant.history")}
      source={source}
      render={(rows) => (
        <ul className="divide-y divide-border">
          {rows.map((c) => (
            <li key={c.id}>
              <button type="button" aria-current={c.id === conversationId || undefined} onClick={() => onPick(c.id)} className="block w-full rounded-md px-2 py-2 text-left hover:bg-raised aria-[current]:bg-accent/10">
                <span className="line-clamp-2 break-words text-sm">{splitPrompt(c.preview).text || c.title}</span>
                <span className="block text-xs text-muted">{new Date(c.updated_at).toLocaleString()}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    />
  );
}
