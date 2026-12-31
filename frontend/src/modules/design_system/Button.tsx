// SPDX-License-Identifier: LicenseRef-ABPM
import { forwardRef, type ButtonHTMLAttributes } from "react";
import { Link, type LinkProps } from "react-router-dom";
import { cn } from "@/shared/cn";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-bg hover:bg-accent/90 shadow-glow",
  secondary: "bg-raised text-text border border-border hover:border-accent/60",
  ghost: "text-muted hover:text-text hover:bg-raised",
  danger: "bg-danger text-bg hover:bg-danger/90",
};

/** Wygląd przycisku dla elementów, które nie są `<button>` (np. `<a href>` do pobrania pliku). */
export function buttonClass(variant: Variant = "secondary", className?: string) {
  return cn("inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors", VARIANTS[variant], className);
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  busy?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", busy = false, className, disabled, children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium",
        "transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        VARIANTS[variant],
        className,
      )}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...rest}
    >
      {children}
    </button>
  );
});

/** Przejście do podwidoku wyglądające jak przycisk (np. „Dodaj …” → `/…/new`). */
export function LinkButton({ to, variant = "secondary", className, children, ...rest }: Omit<LinkProps, "className"> & { variant?: Variant; className?: string }) {
  return (
    <Link
      to={to}
      className={buttonClass(variant, className)}
      {...rest}
    >
      {children}
    </Link>
  );
}
