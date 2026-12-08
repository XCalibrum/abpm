// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";
import { cn } from "@/shared/cn";
import { PageHeader, type Crumb } from "./PageHeader";

/**
 * Szkielet każdego ekranu: pełna szerokość okna, nagłówek z akcjami w prawym górnym rogu,
 * treść jako karty (`Card`) albo siatka kafelków (`TileGrid`).
 */
export function Page({ title, crumbs, actions, children, className }: { title: string; crumbs?: Crumb[]; actions?: ReactNode; children: ReactNode; className?: string; }) {
  return (
    <section className={cn("w-full", className)}>
      <PageHeader title={title} crumbs={crumbs} actions={actions} />
      <div className="space-y-4">{children}</div>
    </section>
  );
}

/** Siatka kart ekranu szczegółów: dwie kolumny na szerokim ekranie, karty w rzędzie równej wysokości. */
export function CardGrid({ children }: { children: ReactNode }) {
  return <div className="grid gap-4 lg:grid-cols-2">{children}</div>;
}

/** Komunikat błędu ekranu (nad kartami). */
export function Alert({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}
