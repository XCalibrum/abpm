// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Miejsce w aplikacji, w którym pojawia się tekst, z przedrostka jego klucza (np. `process.*` → Procesy).
 * Kolejność obszarów to kolejność grup w zakładce Języki. Nieznany przedrostek trafia do „Wspólne elementy”.
 */
export const TEXT_AREAS = ["agents", "processes", "runs", "tasks", "forms", "objects", "pages", "triggers", "connections", "chat", "users", "settings", "common"] as const;
export type TextArea = (typeof TEXT_AREAS)[number];

const BY_PREFIX: Record<string, TextArea> = {
  agent: "agents", skill: "agents", knowledge: "agents", memory: "agents", history: "agents", model: "agents", ai: "agents", octopus: "agents", library: "agents",
  process: "processes", proc: "processes", publish: "processes", transfer: "processes", version: "processes", src: "processes",
  run: "runs", live: "runs", log: "runs", results: "runs", repair: "runs", queue: "runs",
  task: "tasks", tasks: "tasks",
  form: "forms", forms_lib: "forms",
  obj: "objects", record: "objects", quick: "objects", related: "objects",
  pages: "pages",
  trigger: "triggers",
  svc: "connections", op: "connections", cred: "connections", mcp: "connections",
  chat: "chat", assistant: "chat",
  user: "users", role: "users", perm: "users", auth: "users", sso: "users", password: "users",
  settings: "settings", mail: "settings", commands: "settings", langs: "settings", theme: "settings",
};

export function textArea(key: string): TextArea {
  return BY_PREFIX[key.slice(0, key.indexOf("."))] ?? "common";
}

/** Klucze ułożone obszarami (w kolejności TEXT_AREAS), w obszarze alfabetycznie. */
export function byArea(keys: string[]): string[] {
  const rank = (k: string) => TEXT_AREAS.indexOf(textArea(k));
  return [...keys].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}
