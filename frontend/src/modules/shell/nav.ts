// SPDX-License-Identifier: LicenseRef-ABPM
import { BookOpen, Bot, ClipboardCheck, Compass, Database, FileText, LayoutDashboard, Radio, PanelsTopLeft, Play, KeyRound, Network, Package, Plug, Settings, Sparkles, Users, UsersRound, Workflow, Zap, type LucideIcon } from "lucide-react";

/** Jedno uprawnienie albo kilka, z których wystarcza dowolne. */
export type Requirement = string | string[];

export interface NavItem {
  to: string;
  labelKey: string;
  icon: LucideIcon;
  /** uprawnienie potrzebne, by pozycja była w menu (brak = każdy zalogowany); serwer i tak pilnuje dostępu */
  permission?: Requirement;
}

export interface NavGroup {
  /** Grupa bez nagłówka (`labelKey` pusty) to pozycje główne. */
  labelKey: string;
  items: NavItem[];
}

/** Menu: System (Procesy, Agenci) · Praca (Zadania, Formularze, Strony) · Monitoring (Przebiegi, Dziennik na żywo) · Konfiguracja (Skille, Wiedza, Usługi zewnętrzne, Poświadczenia, MCP) · Ustawienia. */
export const NAV_GROUPS: NavGroup[] = [
  {
    labelKey: "nav.group.system",
    items: [
      { to: "/processes", labelKey: "nav.processes", icon: Workflow, permission: "process.manage" },
      { to: "/agents", labelKey: "nav.agents", icon: Bot, permission: "agent.manage" },
    ],
  },
  {
    labelKey: "nav.group.work",
    items: [
      { to: "/tasks", labelKey: "nav.tasks", icon: ClipboardCheck, permission: "task.work" },
      { to: "/forms", labelKey: "nav.forms", icon: FileText, permission: "form.use" },
      { to: "/pages", labelKey: "nav.pages", icon: LayoutDashboard },
      { to: "/guides", labelKey: "nav.guides", icon: Compass },
    ],
  },
  {
    labelKey: "nav.group.monitoring",
    items: [
      { to: "/runs", labelKey: "nav.runs", icon: Play, permission: ["process.run", "audit.read"] },
      { to: "/log", labelKey: "nav.log", icon: Radio, permission: ["agent.run", "process.run", "audit.read"] },
    ],
  },
  {
    labelKey: "nav.group.configuration",
    items: [
      { to: "/config/skills", labelKey: "nav.skills", icon: Sparkles, permission: "skill.manage" },
      { to: "/config/knowledge", labelKey: "nav.knowledge", icon: BookOpen, permission: "skill.manage" },
      { to: "/config/services", labelKey: "nav.services", icon: Plug, permission: "service.manage" },
      { to: "/config/credentials", labelKey: "nav.credentials", icon: KeyRound, permission: "credential.manage" },
      { to: "/config/mcp", labelKey: "nav.mcp", icon: Network, permission: "mcp.manage" },
      { to: "/config/triggers", labelKey: "nav.triggers", icon: Zap, permission: "service.manage" },
      { to: "/config/pages", labelKey: "nav.pages_config", icon: PanelsTopLeft, permission: "object.manage" },
      { to: "/config/objects", labelKey: "nav.objects", icon: Database, permission: "object.manage" },
      { to: "/config/sharing", labelKey: "nav.sharing", icon: Package, permission: ["object.manage", "skill.manage", "agent.manage", "process.manage", "service.manage", "mcp.manage"] },
    ],
  },
  {
    labelKey: "",
    items: [
      { to: "/settings", labelKey: "nav.settings", icon: Settings, permission: "settings.manage" },
      { to: "/config/users", labelKey: "nav.users", icon: Users, permission: "user.manage" },
      { to: "/config/groups", labelKey: "nav.groups", icon: UsersRound, permission: "user.manage" },
    ],
  },
];
