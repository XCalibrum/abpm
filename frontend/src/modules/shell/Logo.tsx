// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "@/shared/cn";

/** Znak Calibrum. Dekoracyjny: nazwę podaje napis obok. */
export function LogoMark({ size = 24, className }: { size?: number; className?: string }) {
  return <img src="/logo.png" width={size} height={size} alt="" aria-hidden="true" className={className} />;
}

export function Logo({ name, className }: { name: string; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <LogoMark size={26} />
      <span className="text-sm font-semibold tracking-widest text-text">{name}</span>
    </span>
  );
}
