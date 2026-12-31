// SPDX-License-Identifier: LicenseRef-ABPM
import { useId, type FormEvent, type ReactNode } from "react";
import { useT } from "@/shared/i18n";
import { Button, LinkButton } from "./Button";
import { AutoSaveStatus, useAutoSave, type AutoSave } from "./autoSave";
import { AuditCard, type AuditInfo } from "./AuthorLine";
import { Card } from "./Card";
import type { CommentTarget } from "./Comments";
import { FormErrorSummary } from "./FormErrorSummary";
import { Page } from "./Page";
import { useReadOnly } from "./readOnly";
import type { Crumb } from "./PageHeader";

export interface FormPageProps {
  title: string;
  crumbs: Crumb[];
  /** zapis; przy `autoSave` zwraca `false`, gdy się nie udał, i nie opuszcza widoku */
  onSubmit: () => unknown;
  /**
   * Edycja bez „Zapisz” i „Anuluj”: wszystko, co trafia do zapisu (`null` = jeszcze się wczytuje).
   * Bez tej właściwości formularz ma przyciski (tworzenie, sekrety).
   */
  autoSave?: unknown;
  /** zapis prowadzony przez stronę (`useAutoSave`), gdy widok ma podwidoki albo własne opóźnienie */
  auto?: AutoSave;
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
  /** element z komentarzami (ekran edycji istniejącego elementu) */
  comments?: CommentTarget;
  /** tytuł karty z polami; razem z `collapseKey` karta jest zwijana */
  cardTitle?: string;
  collapseKey?: string;
  /** dzieci to samodzielne sekcje (`Card`): bez wspólnej karty bez tytułu wokół nich */
  sections?: boolean;
  children: ReactNode;
}

/**
 * Formularz jako podwidok (zamiast okna): breadcrumb i akcje w nagłówku — jak na każdym ekranie —
 * pola w karcie, błędy nad kartą.
 */
export function FormPage({ title, crumbs, onSubmit, cancelTo, submitLabel, autoSave, auto: ownAuto, busy, errors = [], extraActions, aside, below, audit, comments, cardTitle, collapseKey, sections, children }: FormPageProps) {
  const t = useT();
  const formId = useId();
  const readOnly = useReadOnly();
  const inner = useAutoSave(readOnly ? null : (autoSave ?? null), onSubmit);
  const automatic = autoSave !== undefined || !!ownAuto;
  const auto = ownAuto ?? inner;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (readOnly) return;
    void (automatic ? auto.flush() : onSubmit());
  };
  // bez uprawnienia do zmiany pola są zablokowane, żeby nie wpisywać czegoś, co się nie zapisze
  const fields = readOnly ? (
    <fieldset disabled className="min-w-0 space-y-4">
      {children}
    </fieldset>
  ) : (
    children
  );
  return (
    <Page
      title={title}
      crumbs={crumbs}
      comments={comments}
      actions={
        <>
          {readOnly && <span className="text-xs text-muted">{t("common.view_only")}</span>}
          {!readOnly && automatic && <AutoSaveStatus state={auto.state} onRetry={() => void auto.flush()} />}
          {extraActions}
          {!readOnly && !automatic && (
            <>
              <LinkButton to={cancelTo} replace variant="ghost">
                {t("common.cancel")}
              </LinkButton>
              <Button type="submit" form={formId} variant="primary" busy={busy}>
                {submitLabel ?? t("common.save")}
              </Button>
            </>
          )}
        </>
      }
    >
      <FormErrorSummary messages={errors} />
      <div className={aside ? "grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]" : undefined}>
        {sections ? (
          <form id={formId} onSubmit={submit} noValidate className="min-w-0 space-y-4">
            {fields}
          </form>
        ) : (
          <Card title={cardTitle} collapseKey={collapseKey}>
            <form id={formId} onSubmit={submit} noValidate className="space-y-4">
              {fields}
            </form>
          </Card>
        )}
        {aside}
      </div>
      {below}
      {audit && <AuditCard audit={audit} />}
    </Page>
  );
}
