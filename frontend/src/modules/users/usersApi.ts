// SPDX-License-Identifier: LicenseRef-ABPM
export interface UserItem {
  id: string;
  username: string;
  display_name: string;
  email?: string | null;
  /** połączone z osobą w domenie */
  linked?: boolean;
  is_active: boolean;
  locked: boolean;
  has_password: boolean;
  source?: "local" | "domain";
  domain?: string | null;
  roles: string[];
  permissions: string[];
  custom_permissions: boolean;
}

/** Co formularz konta może zaproponować (`GET /user-options`). */
export interface UserOptions {
  mail_ready: boolean;
  domain: string | null;
}

export interface RoleItem {
  role: string;
  name: string;
  description: string;
  permissions: string[];
  builtin: boolean;
  changed: boolean;
  locked: boolean;
  deletable: boolean;
  users: number;
}

export interface PermissionGroup {
  group: string;
  permissions: string[];
}

export const BASE = "/config/users";
