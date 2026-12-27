// SPDX-License-Identifier: LicenseRef-ABPM
// Kawałki odpowiedzi agenta wspólne dla rozmowy i podczatu zlecenia: użyte narzędzia i pliki z wynikami.
import { CheckCircle2, Download, ExternalLink, FileText, Loader2, TriangleAlert, Wrench } from "lucide-react";
import { useT } from "@/shared/i18n";
import { isImage, toolLabel, type ArtifactItem, type RunEventItem } from "./chatApi";

export interface ToolUse {
  id: string;
  name: string;
  ok: boolean | null;
}

const DELEGATE_TOOL = "delegate_to_agent";

/**
 * Narzędzia z zdarzeń przebiegu. Wywołanie delegacji, które ma już własny wpis „zlecił robotę” (jest zdarzenie
 * `delegation`), nie pokazuje się drugi raz. Odmowa (np. limit) nie ma zdarzenia, więc zostaje na liście.
 */
export function toolsFrom(events: RunEventItem[]): ToolUse[] {
  const uses: ToolUse[] = [];
  const delegations = new Map<string, string>();
  for (const e of events) {
    if (e.kind === "delegation") delegations.set(String(e.data.child_run_id ?? ""), String(e.data.status ?? ""));
    if (e.kind === "tool_use") uses.push({ id: String(e.data.id ?? ""), name: String(e.data.name ?? ""), ok: null });
    if (e.kind === "tool_result") {
      const use = uses.find((u) => u.id === e.data.tool_use_id);
      if (use) use.ok = !e.data.is_error;
    }
  }
  const hidden = new Set<ToolUse>();
  for (const status of delegations.values()) {
    const ok = status === "succeeded" ? true : status === "running" || status === "queued" ? null : false;
    const open = uses.filter((u) => u.name.endsWith(DELEGATE_TOOL) && !hidden.has(u));
    const match = open.find((u) => u.ok === ok) ?? open.find((u) => u.ok === null);
    if (match) hidden.add(match);
  }
  return uses.filter((u) => !hidden.has(u));
}

export function ToolList({ tools, labels }: { tools: ToolUse[]; labels: Record<string, string> }) {
  const t = useT();
  if (!tools.length) return null;
  return (
    <ul aria-label={t("chat.tools_used")} className="space-y-0.5 text-xs text-muted">
      {tools.map((u) => (
        <li key={u.id} className="flex items-center gap-1.5">
          {u.ok === null ? <Loader2 size={12} className="animate-spin" aria-hidden /> : u.ok ? <CheckCircle2 size={12} className="text-success" aria-hidden /> : <TriangleAlert size={12} className="text-warning" aria-hidden />}
          <Wrench size={12} aria-hidden />
          <span className="min-w-0 break-words">{u.name.endsWith(DELEGATE_TOOL) ? t("delegation.tool") : toolLabel(u.name, labels, t)}</span>
        </li>
      ))}
    </ul>
  );
}

export function Artifacts({ items }: { items: ArtifactItem[] }) {
  const t = useT();
  if (!items.length) return null;
  return (
    <ul aria-label={t("chat.results")} className="flex flex-wrap gap-2">
      {items.map((a) =>
        a.kind === "file" && isImage(a.name) ? (
          <li key={a.id} className="w-full max-w-2xl space-y-1">
            <img src={`/api/artifacts/${a.id}/preview`} alt={a.name} className="max-h-96 rounded-md border border-border bg-white object-contain" />
            <a href={`/api/artifacts/${a.id}/download`} className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-text">
              <Download size={12} aria-hidden />
              {a.name}
            </a>
          </li>
        ) : a.kind === "file" ? (
          <li key={a.id}>
            <a href={`/api/artifacts/${a.id}/download`} className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-2 py-1 text-xs hover:border-accent/60">
              <FileText size={12} aria-hidden />
              {a.name}
              <Download size={12} aria-hidden />
            </a>
          </li>
        ) : (
          <li key={a.id}>
            <a href={a.location} target="_blank" rel="noopener noreferrer" className="inline-flex max-w-xs items-center gap-1.5 truncate rounded-md border border-border bg-surface px-2 py-1 text-xs hover:border-accent/60">
              <ExternalLink size={12} aria-hidden />
              <span className="truncate">{a.name}</span>
            </a>
          </li>
        ),
      )}
    </ul>
  );
}
