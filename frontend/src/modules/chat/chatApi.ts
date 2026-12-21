// SPDX-License-Identifier: LicenseRef-ABPM
export type RunStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled" | "timeout";

export interface AttachmentItem {
  id: string;
  name: string;
  size: number;
  content_type: string;
  run_id: string | null;
}

export interface RunItem {
  id: string;
  agent_id: string;
  conversation_id: string | null;
  status: RunStatus;
  prompt: string;
  result_text: string | null;
  error: string | null;
  model: string | null;
  runtime_version: string | null;
  cost_usd: number | null;
  num_turns: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  attachments?: AttachmentItem[];
}

export interface RunEventItem {
  seq?: number;
  kind: "session" | "text_delta" | "text" | "tool_use" | "tool_result" | "delegation" | "result" | "status" | "state";
  data: Record<string, unknown>;
}

export interface ConversationSummary {
  id: string;
  agent_id: string;
  title: string;
  favorite: boolean;
  /** tagi tej osoby (prywatne), alfabetycznie */
  tags?: string[];
  created_at: string;
  updated_at: string;
}

export interface TagCount {
  tag: string;
  count: number;
}

export interface ConversationPage {
  items: ConversationSummary[];
  total: number;
}

/** Model i zajętość kontekstu po ostatniej odpowiedzi (przybliżenie z danych dostawcy). */
export interface ConversationContext {
  model: string | null;
  runtime: string;
  used: number | null;
  window: number | null;
}

export interface ConversationDetail extends ConversationSummary {
  messages: RunItem[];
  pending_attachments: AttachmentItem[];
  can_read_files?: boolean;
  context?: ConversationContext | null;
}

const IMAGE_EXT = /\.(svg|png|jpe?g|gif|webp)$/i;
export const isImage = (name: string): boolean => IMAGE_EXT.test(name);

export interface ArtifactItem {
  id: string;
  run_id: string;
  kind: "file" | "link";
  name: string;
  location: string;
  size: number | null;
}

/** Element utworzony przez agenta-przewodnika w rozmowie (rejestr A21). */
export interface BuilderItem {
  type: "service" | "skill" | "knowledge" | "agent" | "process" | "object" | "record" | "page";
  id: string;
  title: string;
  link: string;
}

export const ACTIVE: RunStatus[] = ["queued", "running"];

/**
 * Zdarzenia uruchomienia (SSE) przez `fetch` + strumień — działa także z nagłówkiem logowania
 * (EventSource go nie wysyła). Kończy się po zdarzeniu `status` albo przerwaniu (`signal`).
 */
export async function streamRun(runId: string, onItem: (item: RunEventItem) => void, signal: AbortSignal): Promise<void> {
  const res = await fetch(`/api/runs/${runId}/stream`, { headers: { Accept: "text/event-stream" }, signal });
  if (!res.ok || !res.body) return;
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut = buffer.indexOf("\n\n");
    while (cut >= 0) {
      const frame = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      cut = buffer.indexOf("\n\n");
      const data = frame
        .split("\n")
        .filter((l) => l.startsWith("data: "))
        .map((l) => l.slice(6))
        .join("\n");
      if (!data) continue;
      try {
        onItem(JSON.parse(data) as RunEventItem);
      } catch {
        /* uszkodzona ramka — pomijamy */
      }
    }
  }
}

const BUILTIN_LABELS: Record<string, string> = {
  Read: "chat.tool.read",
  Glob: "chat.tool.read",
  Grep: "chat.tool.read",
  Write: "chat.tool.write",
  Edit: "chat.tool.write",
  Bash: "chat.tool.shell",
  WebFetch: "chat.tool.web",
  WebSearch: "chat.tool.web",
};

/** Czytelna nazwa narzędzia: `mcp__abpm__x__y` → tytuł z katalogu, wbudowane → klucz i18n. */
export function toolLabel(name: string, catalog: Record<string, string>, t: (key: string) => string): string {
  if (name.startsWith("mcp__abpm__")) return catalog[name.slice("mcp__abpm__".length)] ?? name.slice("mcp__abpm__".length);
  if (name.startsWith("mcp__")) return name.slice(5).replace("__", " · ");
  const key = BUILTIN_LABELS[name];
  return key ? t(key) : name;
}
