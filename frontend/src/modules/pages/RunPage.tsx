// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, Page, ProgressIndicator } from "@/modules/design_system";
import { FormFill, initialValues, type Values } from "@/modules/forms";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useLocalizedPage } from "./localize";
import { Started, type ProcessAsk } from "./PageButton";
import { pagePath, type PageDetail } from "./pagesApi";

/**
 * Formularz startu procesu z przycisku strony (`/pages/:pageId/run/:componentId`). Pola, których wartość dają
 * parametry strony albo sam proces, nie są pokazywane. Dostęp jak do strony.
 */
export function PageRunPage() {
  const t = useT();
  const { pageId = "", componentId = "" } = useParams();
  const [search] = useSearchParams();
  const params = search.get("params") ?? "";
  const q = params ? `?params=${encodeURIComponent(params)}` : "";
  const url = `/pages/${pageId}/components/${componentId}/process${q}`;
  const [rawPage, setPage] = useState<PageDetail | null>(null);
  const page = useLocalizedPage(rawPage);
  const [ask, setAsk] = useState<ProcessAsk | null>(null);
  const [values, setValues] = useState<Values>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ runId: string | null } | null>(null);
  useEffect(() => {
    api<PageDetail>(`/pages/${pageId}`).then(setPage, () => setPage(null));
    api<ProcessAsk>(url).then(
      (a) => {
        setAsk(a);
        setValues(a.form ? initialValues(a.form) : {});
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [pageId, url]);
  const submit = async () => {
    setBusy(true);
    setError(null);
    setErrors({});
    try {
      const out = await api<{ run_id: string; can_open: boolean }>(url, { method: "POST", body: { values: ask?.form ? values : {} } });
      setDone({ runId: out.can_open ? out.run_id : null });
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues : [];
      setErrors(Object.fromEntries(issues.map((i) => [(i.path ?? "").replace(/^values\./, ""), i.message])));
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  let back: Record<string, string> = {};
  try {
    back = JSON.parse(params || "{}") as Record<string, string>;
  } catch {
    // zepsuty adres: wracamy na stronę bez parametrów
  }
  return (
    <Page
      title={ask?.name ?? t("pages.button.process")}
      crumbs={[
        { label: t("nav.pages"), to: "/pages" },
        { label: page?.name ?? "…", to: pagePath(pageId, back) },
      ]}
    >
      {!ask && !error && <ProgressIndicator active step={t("pages.loading")} />}
      {!ask && error && <Alert>{error}</Alert>}
      {ask && (
        <Card title={ask.name} collapseKey="page.run">
          <div className="space-y-4">
            {ask.description && <p className="text-sm text-muted">{ask.description}</p>}
            {done ? (
              <Started name={ask.name} runId={done.runId} />
            ) : (
              <>
                {ask.form && <FormFill form={ask.form} translateScope={`process:${ask.process_id}:in`} values={values} onChange={setValues} errors={errors} label={t("run.inputs")} />}
                {error && <Alert>{error}</Alert>}
                <ProgressIndicator active={busy} />
                <div className="flex justify-end">
                  <Button variant="primary" busy={busy} onClick={() => void submit()}>
                    {t("pages.button.process")}
                  </Button>
                </div>
              </>
            )}
          </div>
        </Card>
      )}
    </Page>
  );
}
