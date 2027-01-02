// SPDX-License-Identifier: LicenseRef-ABPM
import { ContactRound, BarChart3, BookOpen, Bot, Cable, ClipboardCheck, Compass, Database, FileText, AudioLines, Gamepad2, Mail, Library, LayoutDashboard, Radio, PanelsTopLeft, Play, KeyRound, ListChecks, Network, Package, Plug, Settings, Sparkles, Users, Workflow, Zap, type LucideIcon } from "lucide-react";

/** Jedno uprawnienie albo kilka, z których wystarcza dowolne. */
export type Requirement = string | string[];

export interface NavItem {
  to: string;
  labelKey: string;
  icon: LucideIcon;
  /** uprawnienie potrzebne, by pozycja była w menu (brak = każdy zalogowany); serwer i tak pilnuje dostępu */
  permission?: Requirement;
  /** pozycja podrzędna (pod pozycją menu przed nią) */
  nested?: boolean;
}

export interface NavGroup {
  /** Grupa bez nagłówka (`labelKey` pusty) to pozycje główne. */
  labelKey: string;
  items: NavItem[];
}

/** Menu: System (Procesy, Agenci, Zadania) · Praca (Formularze, Strony) · Monitoring (Przebiegi, Dziennik na żywo, Wykorzystanie AI) · Konfiguracja (Skille, Wiedza, Usługi zewnętrzne, Poświadczenia, MCP) · Ustawienia. */
export const NAV_GROUPS: NavGroup[] = [
  {
    labelKey: "nav.group.system",
    items: [
      { to: "/processes", labelKey: "nav.processes", icon: Workflow, permission: ["process.manage", "process.run"] },
      { to: "/agents", labelKey: "nav.agents", icon: Bot, permission: ["agent.manage", "agent.run"] },
      { to: "/tasks", labelKey: "nav.tasks", icon: ClipboardCheck, permission: "task.work" },
    ],
  },
  {
    labelKey: "nav.group.work",
    items: [
      { to: "/forms", labelKey: "nav.forms", icon: FileText, permission: "form.use" },
      { to: "/pages", labelKey: "nav.pages", icon: LayoutDashboard, permission: "page.use" },
      { to: "/guides", labelKey: "nav.guides", icon: Compass, permission: ["guide.use", "guide.manage"] },
      { to: "/library", labelKey: "nav.library", icon: Library, permission: "library.view" },
    ],
  },
  {
    labelKey: "nav.group.monitoring",
    items: [
      { to: "/runs", labelKey: "nav.runs", icon: Play, permission: ["monitor.view", "audit.read"] },
      { to: "/log", labelKey: "nav.log", icon: Radio, permission: ["monitor.view", "audit.read"] },
      { to: "/usage", labelKey: "nav.usage", icon: BarChart3, permission: "usage.view" },
    ],
  },
  {
    labelKey: "nav.group.configuration",
    items: [
      { to: "/config/skills", labelKey: "nav.skills", icon: Sparkles, permission: "skill.view" },
      { to: "/config/knowledge", labelKey: "nav.knowledge", icon: BookOpen, permission: "skill.view" },
      { to: "/config/services", labelKey: "nav.services", icon: Plug, permission: "service.view" },
      { to: "/config/credentials", labelKey: "nav.credentials", icon: KeyRound, permission: "credential.view" },
      { to: "/config/mcp", labelKey: "nav.mcp", icon: Network, permission: "mcp.view" },
      { to: "/config/triggers", labelKey: "nav.triggers", icon: Zap, permission: ["trigger.view", "object.manage"] },
      { to: "/config/guests", labelKey: "nav.guests", icon: ContactRound, permission: "guest.manage", nested: true },
      { to: "/config/pages", labelKey: "nav.pages_config", icon: PanelsTopLeft, permission: "object.view" },
      { to: "/config/objects", labelKey: "nav.objects", icon: Database, permission: ["object.view", "record.view"] },
      { to: "/config/sharing", labelKey: "nav.sharing", icon: Package, permission: "sharing.view" },
    ],
  },
  {
    labelKey: "",
    items: [
      { to: "/settings", labelKey: "nav.settings", icon: Settings, permission: "settings.manage" },
      { to: "/config/users", labelKey: "nav.users_groups", icon: Users, permission: "user.manage" },
    ],
  },
];

/** Ikony, które dodatek może wybrać w `menu.icon` (domyślnie wtyczka z przewodem). */
const ADDON_ICONS: Record<string, LucideIcon> = { remote: Gamepad2, mail: Mail, talk: AudioLines, test: ListChecks };
export const addonIcon = (name?: string): LucideIcon => ADDON_ICONS[name ?? ""] ?? Cable;

/** Dodatki w menu: pod wskazaną pozycją (np. MCP → UDM, `nested: false` = na tym samym poziomie), inaczej na końcu
 * Konfiguracji. Nazwa dodatku nie jest tłumaczona (`t` oddaje nieznany klucz bez zmian). */
export function withAddons(groups: NavGroup[], addons: { id: string; menu?: { label: string; after?: string; permission?: string; nested?: boolean; icon?: string } | null }[]): NavGroup[] {
  const out = groups.map((g) => ({ ...g, items: [...g.items] }));
  for (const { id, menu } of addons) {
    if (!menu) continue;
    const item: NavItem = { to: `/addons/${id}`, labelKey: menu.label, icon: addonIcon(menu.icon), permission: menu.permission };
    const group = out.find((g) => g.items.some((i) => i.to === menu.after));
    if (group) group.items.splice(group.items.findIndex((i) => i.to === menu.after) + 1, 0, { ...item, nested: menu.nested ?? true });
    else out.find((g) => g.labelKey === "nav.group.configuration")?.items.push(item);
  }
  return out;
}
