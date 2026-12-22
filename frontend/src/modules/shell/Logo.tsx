// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "@/shared/cn";
import { useLogo } from "@/shared/look";
import { CompanyLogo } from "./CompanyLogo";

/** Znak produktu. Gdy firma wgrała własne logo, zastępuje ono znak XBPM. Dekoracyjny: nazwę podaje napis obok. */
export function LogoMark({ size = 24, className }: { size?: number; className?: string }) {
  const company = useLogo();
  if (company) return <CompanyLogo height={size} className={className} />;
  return <img src="/logo.png" width={size} height={size} alt="" aria-hidden="true" className={className} />;
}

/** Znak z nazwą. Własne logo firmy występuje samo, bez nazwy XBPM. */
export function Logo({ name, className }: { name: string; className?: string }) {
  const company = useLogo();
  if (company) return <CompanyLogo height={32} className={className} />;
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <LogoMark size={26} />
      <span className="text-sm font-semibold tracking-widest text-text">{name}</span>
    </span>
  );
}
