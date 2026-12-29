// SPDX-License-Identifier: LicenseRef-ABPM
import { useElementIcon } from "@/modules/design_system";
import { cn } from "@/shared/cn";
import type { AvatarColor } from "./agentsApi";

export const AVATAR_HEX: Record<AvatarColor, string> = {
  blue: "#1967d2",
  teal: "#00796b",
  green: "#2e7d32",
  amber: "#9a5b00",
  orange: "#c2410c",
  red: "#c62828",
  pink: "#ad1457",
  violet: "#6a1b9a",
};

/** Inicjały: pierwsze litery dwóch pierwszych słów nazwy. */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  return (words.length > 1 ? `${words[0]?.[0] ?? ""}${words[1]?.[0] ?? ""}` : (words[0] ?? "?").slice(0, 2)).toUpperCase();
}

/** Znak agenta: własna ikona (`id`) albo kolorowy kafelek z inicjałami (ten sam rozmiar co ikony kafelków). */
export function AgentAvatar({ id, name, color, size = 40, imageSize, className }: { id?: string; name: string; color: AvatarColor; size?: number; /** rozmiar własnej ikony, gdy ma być inny niż inicjałów (np. większa na kafelku) */ imageSize?: number; className?: string }) {
  const url = useElementIcon(id ? { kind: "agent", id } : null);
  if (url) return <img src={url} alt="" aria-hidden data-avatar="" className={cn("shrink-0 rounded-lg object-cover", className)} style={{ width: imageSize ?? size, height: imageSize ?? size }} />;
  return (
    <span
      aria-hidden
      data-avatar=""
      className={cn("grid shrink-0 select-none place-items-center rounded-lg font-semibold text-white", className)}
      style={{ width: size, height: size, backgroundColor: AVATAR_HEX[color], fontSize: Math.round(size * 0.38) }}
    >
      {initials(name)}
    </span>
  );
}
