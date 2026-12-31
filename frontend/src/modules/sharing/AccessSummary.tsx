// SPDX-License-Identifier: LicenseRef-ABPM
import { BookOpen, Bot, Database, FileText, KeyRound, Network, Plug, Sparkles, Workflow, Zap, type LucideIcon } from "lucide-react";
import { useCallback, useState } from "react";
import { Switch, Tabs, type TabItem } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { KindPicker } from "./PackageBuilderPage";
import type { PickItem } from "./sharingApi";

/** Rodzaje elementów z widocznością (to, co obsługuje `/sharing/access/{rodzaj}`), w kolejności zakładek. */
const ACCESS_KINDS = ["agent", "process", "object", "skill", "knowledge", "service", "mcp", "trigger", "credential", "form_template", "guide"] as const;
type AccessKind = (typeof ACCESS_KINDS)[number];

const ICONS: Record<AccessKind, LucideIcon> = {
  agent: Bot,
  process: Workflow,
  object: Database,
  skill: Sparkles,
  knowledge: BookOpen,
  service: Plug,
  mcp: Network,
  trigger: Zap,
  credential: KeyRound,
  form_template: FileText,
  guide: BookOpen,
};

/**
 * Do czego użytkownik ma dostęp: zakładki rodzajów i ta sama lista co w kreatorze paczki (szukanie, strony po stronie
 * serwera), tylko do odczytu. Przy każdym elemencie powód dostępu: właściciel, wprost, przez grupę (z nazwą) albo publiczny.
 */
export function AccessSummary({ userId, isAdmin }: { userId: string; isAdmin: boolean }) {
  const t = useT();
  const [kind, setKind] = useState<AccessKind>("agent");
  const [withPublic, setWithPublic] = useState(false);
  const urlFor = useCallback(
    (k: string, q: string, limit: number, offset: number) =>
      `/sharing/access/${k}?user_id=${encodeURIComponent(userId)}&q=${encodeURIComponent(q)}&limit=${limit}&offset=${offset}&include_public=${withPublic}`,
    [userId, withPublic],
  );
  const tabs: TabItem<AccessKind>[] = ACCESS_KINDS.map((k) => ({ value: k, label: t(`access.kind.${k}`), icon: ICONS[k] }));
  const via = (it: PickItem) => (
    <span className="flex shrink-0 flex-wrap justify-end gap-1">
      {(it.via ?? []).map((v) => (
        <span key={v} className="rounded-full bg-raised px-2 py-0.5 text-xs text-muted">
          {v === "group" ? t("access.via.group", { names: (it.groups ?? []).join(", ") }) : t(`access.via.${v}`)}
        </span>
      ))}
    </span>
  );
  return (
    <div className="space-y-3">
      {isAdmin && <p className="text-xs text-muted">{t("user.access.admin")}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <Tabs<AccessKind> label={t("user.access.kinds")} value={kind} items={tabs} onChange={setKind} />
        </div>
        <Switch checked={withPublic} onChange={setWithPublic} label={t("user.access.public")} />
      </div>
      <KindPicker key={`${kind}:${withPublic}`} kind={kind} readOnly urlFor={urlFor} meta={via} emptyText={t("user.access.none")} />
    </div>
  );
}
