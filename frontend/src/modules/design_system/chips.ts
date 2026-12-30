// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "@/shared/cn";

/** Opcje filtra jako osobne, rozsunięte przyciski: kilka zaznaczonych obok siebie się nie zlewa. */
export const CHIPS = "flex flex-wrap gap-1.5";

export const chip = (on: boolean) => cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-sm transition-colors", on ? "border-accent/60 bg-accent/20 font-medium text-text" : "border-border text-muted hover:bg-raised hover:text-text");
