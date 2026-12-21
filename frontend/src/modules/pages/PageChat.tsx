// SPDX-License-Identifier: LicenseRef-ABPM
import { useMemo } from "react";
import { EmbeddedChat, type ChatEndpoints } from "@/modules/chat/EmbeddedChat";
import type { ConversationDetail } from "@/modules/chat/chatApi";
import { api } from "@/shared/api";
import { EMBED_DEFAULTS, type Component } from "./pagesApi";

/** Komponent „Chat z agentem”: rozmowy oglądającego z agentem przez API strony (dostęp dzięki udostępnieniu). */
export function PageChat({ pageId, c, label }: { pageId: string; c: Component; label: string }) {
  const cfg = { ...EMBED_DEFAULTS, ...c };
  const base = `/pages/${pageId}/components/${c.id}/chat`;
  const endpoints = useMemo<ChatEndpoints>(
    () => ({
      overview: () => api(base),
      start: () => api<ConversationDetail>(base, { method: "POST" }),
      load: (id) => api<ConversationDetail>(`${base}/${id}`),
      send: (id, text) => api(`${base}/${id}/messages`, { method: "POST", body: { text } }),
      stop: (id) => api(`${base}/${id}/stop`, { method: "POST" }),
    }),
    [base],
  );
  return <EmbeddedChat key={`${c.id}:${cfg.agent_id}`} endpoints={endpoints} height={cfg.height} showHistory={cfg.show_history} label={label} />;
}
