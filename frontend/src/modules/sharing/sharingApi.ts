// SPDX-License-Identifier: LicenseRef-ABPM
import { BookOpen, Bot, CalendarClock, Compass, Database, KeyRound, LayoutDashboard, Network, Plug, Sparkles, SquareTerminal, Workflow, type LucideIcon } from "lucide-react";

/** Rodzaje elementów w paczce (kolejność zakładek). Serwer tworzy je w swojej kolejności zależności, poświadczenia najpierw. */
export const KINDS = ["object", "service", "mcp", "command", "knowledge", "skill", "agent", "process", "page", "trigger", "guide", "credential"] as const;
/** rodzaje, do których można dołączyć komentarze (obiekty i strony ich nie mają) */
export const COMMENTABLE: ReadonlySet<string> = new Set(["service", "mcp", "knowledge", "skill", "agent", "process", "credential"]);
export type SharingKind = (typeof KINDS)[number];

export interface KindMeta {
  icon: LucideIcon;
  /** uprawnienie do zarządzania tym rodzajem (to samo, które sprawdza serwer) */
  permission: string;
  /** odcień ośmiornicy, która wskakuje do wody z elementem tego rodzaju */
  hue: number;
  /** sposób skoku: każdy rodzaj skacze inaczej */
  jump: "arc" | "spin" | "bomb" | "flop" | "flip" | "slide";
}

export const KIND_META: Record<SharingKind, KindMeta> = {
  credential: { icon: KeyRound, permission: "credential.manage", hue: 48, jump: "flip" },
  object: { icon: Database, permission: "object.manage", hue: 205, jump: "bomb" },
  service: { icon: Plug, permission: "service.manage", hue: 150, jump: "slide" },
  mcp: { icon: Network, permission: "mcp.manage", hue: 265, jump: "spin" },
  command: { icon: SquareTerminal, permission: "command.manage", hue: 0, jump: "bomb" },
  knowledge: { icon: BookOpen, permission: "skill.manage", hue: 40, jump: "flop" },
  skill: { icon: Sparkles, permission: "skill.manage", hue: 320, jump: "flip" },
  agent: { icon: Bot, permission: "agent.manage", hue: 12, jump: "arc" },
  process: { icon: Workflow, permission: "process.manage", hue: 225, jump: "slide" },
  page: { icon: LayoutDashboard, permission: "object.manage", hue: 95, jump: "flop" },
  trigger: { icon: CalendarClock, permission: "service.manage", hue: 175, jump: "arc" },
  guide: { icon: Compass, permission: "guide.manage", hue: 290, jump: "spin" },
};

export const isKind = (value: string): value is SharingKind => (KINDS as readonly string[]).includes(value);

export const BASE = "/config/sharing";

export interface PackageItem {
  kind: SharingKind;
  name: string;
  dependency: boolean;
  /** ile komentarzy jedzie w paczce */
  comments?: number;
}

export interface PackageSummary {
  id: string;
  name: string;
  description: string;
  items: PackageItem[];
  owner_id: string;
  created_at: string;
}

export interface PickItem {
  kind: SharingKind;
  id: string;
  name: string;
  /** podsumowanie dostępu użytkownika: właściciel, wprost, grupa, publiczny */
  via?: string[];
  groups?: string[];
}

export interface Resolved {
  items: (PickItem & { dependency: boolean })[];
  external: { kind: string; name: string }[];
}

export type ImportStatus = "created" | "skipped" | "failed";

export interface ImportResult {
  kind: SharingKind;
  name: string;
  status: ImportStatus;
  message: string;
}

export interface Inspected {
  name: string;
  description: string;
  items: { kind: SharingKind; name: string; status: "new" | "exists"; allowed: boolean; comments?: number; command?: string }[];
  missing: { kind: string; name: string }[];
}

/** Adres pobrania zapisanej paczki jako pliku JSON. */
export const downloadUrl = (id: string) => `/api/transfer/packages/${id}/download`;
