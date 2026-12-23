// SPDX-License-Identifier: LicenseRef-ABPM
/** Start procesu z rozmowy: transkrypt jako dane wejściowe, załączniki rozmowy jako pliki przebiegu. */
import { api } from "@/shared/api";
import type { ConversationDetail } from "./chatApi";

/** Pytania człowieka i odpowiedzi agenta po kolei. */
export function transcript(conv: ConversationDetail, you: string, agent: string): string {
  return conv.messages
    .flatMap((m) => [`**${you}:** ${m.prompt}`, m.result_text ? `**${agent}:** ${m.result_text}` : ""])
    .filter(Boolean)
    .join("\n\n");
}

/** Id plików przebiegu z załączników rozmowy. */
export async function conversationFiles(conv: ConversationDetail): Promise<string[]> {
  const attached = conv.messages.some((m) => m.attachments?.length) || !!conv.pending_attachments?.length;
  if (!attached) return [];
  const r = await api<{ items: { id: string }[] }>(`/conversations/${conv.id}/export-attachments`, { method: "POST" });
  return r.items.map((f) => f.id);
}
