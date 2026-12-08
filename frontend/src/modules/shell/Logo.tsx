// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "@/shared/cn";

/** Znak ABPM: głowa robota z anteną. Dekoracyjny — nazwę podaje napis obok. */
export function LogoMark({ size = 24, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false" className={className}>
      <rect width="32" height="32" rx="8" fill="rgb(var(--accent))" />
      <line x1="16" y1="3.5" x2="16" y2="8" stroke="rgb(var(--surface))" strokeWidth="2" strokeLinecap="round" />
      <circle cx="16" cy="3.5" r="2" fill="#FBBC05" />
      <rect x="6" y="8" width="20" height="16" rx="5" fill="rgb(var(--surface))" />
      <circle cx="12" cy="16" r="2.4" fill="rgb(var(--accent))" />
      <circle cx="20" cy="16" r="2.4" fill="rgb(var(--accent))" />
      <rect x="11" y="27" width="10" height="2.5" rx="1.25" fill="rgb(var(--surface))" />
    </svg>
  );
}

export function Logo({ name, className }: { name: string; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <LogoMark size={26} />
      <span className="text-sm font-semibold tracking-widest text-text">{name}</span>
    </span>
  );
}
