// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { TYPE_ICONS } from "./FormBuilder";
import { alignClass, GRID_CLASS, type Form, type FormField } from "./formModel";

/**
 * Podgląd formularza do wskazania pola: układ sekcji i kolumn jak w formularzu, pole jako przycisk
 * (najechanie podświetla, kliknięcie wybiera). Odstępy zostają pustą komórką, tekst informacyjny nie jest polem.
 * `detail` dopisuje pod etykietą np. opis bieżącego źródła pola.
 */
export function FormPickPreview({
  form,
  label,
  picked,
  onPick,
  detail,
  allow,
}: {
  /** które pola wolno wybrać (reszta wygaszona) */
  allow?: (field: FormField) => boolean;
  form: Form;
  label: string;
  picked?: string | null;
  onPick: (field: FormField) => void;
  detail?: (field: FormField) => string | undefined;
}) {
  const t = useT();
  return (
    <div role="group" aria-label={label} className="space-y-3">
      {form.sections.map((sec, s) => (
        <section key={s} aria-label={sec.title || t("form.section", { n: s + 1 })} className="rounded-lg border border-border p-2">
          {sec.title && <h4 className="mb-1.5 px-1 text-sm font-semibold">{sec.title}</h4>}
          <ul className={cn("grid gap-2", GRID_CLASS[sec.columns ?? 2], alignClass(sec))}>
            {sec.fields.map((f) => {
              if (f.type === "spacer") return <li key={f.key} aria-hidden />;
              const Icon = TYPE_ICONS[f.type];
              if (f.type === "info" || f.type === "object" || f.type === "image") {
                return (
                  <li key={f.key} className="flex items-center gap-2 rounded-md px-2 py-1.5 text-xs text-muted">
                    <Icon size={14} aria-hidden className="shrink-0" />
                    <span className="min-w-0 truncate">{f.label || t(`form.type.${f.type}`)}</span>
                  </li>
                );
              }
              const more = detail?.(f);
              return (
                <li key={f.key}>
                  <button
                    type="button"
                    data-pick-field={f.key}
                    aria-pressed={picked === f.key}
                    disabled={allow ? !allow(f) : false}
                    onClick={() => onPick(f)}
                    className="flex w-full items-start gap-2 rounded-md border border-field bg-surface px-2.5 py-2 text-left text-sm transition-colors enabled:hover:border-accent enabled:hover:bg-accent/5 enabled:hover:ring-2 enabled:hover:ring-accent/30 disabled:cursor-default disabled:opacity-50 aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:ring-2 aria-pressed:ring-accent motion-reduce:transition-none"
                  >
                    <Icon size={15} aria-hidden className="mt-0.5 shrink-0 text-accent" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{f.label}</span>
                      <span className="block truncate text-[11px] text-muted">{more ?? t(`form.type.${f.type}`)}</span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
