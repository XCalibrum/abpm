// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "@/shared/cn";
import { useLogo } from "@/shared/look";

/**
 * Logo firmy z ustawień systemowych (puste, gdy nie ustawiono). Obraz jest już przycięty do PNG z przezroczystym
 * tłem, a tu dostaje stałą wysokość i ograniczoną szerokość, więc nie zepsuje układu strony.
 */
export function CompanyLogo({ height = 40, className }: { height?: number; className?: string }) {
  const id = useLogo();
  if (!id) return null;
  return (
    <img
      src={`/api/images/${encodeURIComponent(id)}/file?v=1`}
      alt=""
      aria-hidden="true"
      style={{ height, maxWidth: height * 5 }}
      className={cn("w-auto object-contain", className)}
    />
  );
}
