// SPDX-License-Identifier: LicenseRef-ABPM
import type { useT } from "@/shared/i18n";

/** Kilka pierwszych nazw i licznik reszty ("A, B, C i jeszcze 97"): lista, która może urosnąć, nigdy nie wylewa się w całości. */
export function namesPreview(t: ReturnType<typeof useT>, names: string[], max = 3): string {
  if (names.length <= max) return names.join(", ");
  return `${names.slice(0, max).join(", ")} ${t("list.more", { count: names.length - max })}`;
}
