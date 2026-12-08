// SPDX-License-Identifier: LicenseRef-ABPM
export interface UserItem {
  id: string;
  username: string;
  display_name: string;
  is_active: boolean;
  locked: boolean;
  has_password: boolean;
  source?: "local" | "domain";
  domain?: string | null;
  roles: string[];
  permissions: string[];
  custom_permissions: boolean;
}

export interface RoleTemplate {
  role: string;
  permissions: string[];
}

export interface PermissionGroup {
  group: string;
  permissions: string[];
}

export const ROLES = ["executor", "skill_author", "agent_author", "process_author", "configurator", "auditor", "administrator"] as const;
export type RoleName = (typeof ROLES)[number];

export const BASE = "/config/users";
