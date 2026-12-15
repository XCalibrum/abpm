// SPDX-License-Identifier: LicenseRef-ABPM
import type { PickerSource } from "./PickerField";

/** Wybór osób (z własnym kontem) w oknie z szukaniem i stronami: przydział zadań, członkowie grup. */
export const PERSON_SOURCE: PickerSource<{ id: string; display_name: string; username: string }> = {
  path: "/sharing/people",
  toItem: (u) => ({ id: u.id, label: u.display_name, detail: u.username }),
};

/** Wybór grup użytkowników w oknie z szukaniem i stronami. */
export const GROUP_SOURCE: PickerSource<{ id: string; name: string; description: string }> = {
  path: "/sharing/groups",
  toItem: (g) => ({ id: g.id, label: g.name, detail: g.description }),
};
