// SPDX-License-Identifier: LicenseRef-ABPM
import { useId, type FormEvent, type ReactNode } from "react";
import { useT } from "@/shared/i18n";
import { Button, LinkButton } from "./Button";
import { AuditCard, type AuditInfo } from "./AuthorLine";
import { Card } from "./Card";
import { FormErrorSummary } from "./FormErrorSummary";
import { Page } from "./Page";
import type { Crumb } from "./PageHeader";

export interface FormPageProps {
  title: string;
  crumbs: Crumb[];
  onSubmit: () => void | Promise<void>;
  /** dokąd prowadzi „Anuluj” (zwykle ostatni element breadcrumbu) */
  cancelTo: string;
  submitLabel?: string;
  busy?: boolean;
  errors?: ReactNode[];
  /** dodatkowe akcje przed Anuluj/Zapisz (np. usuń) */
  extraActions?: ReactNode;
  /** treść obok formularza (np. podsumowanie tylko do odczytu); na wąskim ekranie pod nim */
  aside?: ReactNode;
  /** drugorzędna treść wyświetlana pod kartą formularza */
  below?: ReactNode;
  /** twórca i ostatnio zmieniający edytowanego elementu: karta „Informacje” na końcu strony */
  audit?: AuditInfo;
  children: ReactNode;
}

/**
 * Formularz jako podwidok (zamiast okna): breadcrumb i akcje w nagłówku — jak na każdym ekranie —
 * pola w karcie, błędy nad kartą.
 */
export function FormPage({ title, crumbs, onSubmit, cancelTo, submitLabel, busy, errors = [], extraActions, aside, below, audit, children }: FormPageProps) {
  const t = useT();
  const formId = useId();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void onSubmit();
  };
  return (
    <Page
      title={title}
      crumbs={crumbs}
      actions={
        <>
          {extraActions}
          <LinkButton to={cancelTo} replace variant="ghost">
            {t("common.cancel")}
          </LinkButton>
          <Button type="submit" form={formId} variant="primary" busy={busy}>
            {submitLabel ?? t("common.save")}
          </Button>
        </>
      }
    >
      <FormErrorSummary messages={errors} />
      <div className={aside ? "grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]" : undefined}>
        <Card>
          <form id={formId} onSubmit={submit} noValidate className="space-y-4">
            {children}
          </form>
        </Card>
        {aside}
      </div>
      {below}
      {audit && <AuditCard audit={audit} />}
    </Page>
  );
}
