// SPDX-License-Identifier: LicenseRef-ABPM
import { useT } from "@/shared/i18n";
import type { QueryResult } from "./connectors";

/** tyle kolumn mieści się obok siebie, szersze wiersze są kartami (bez przewijania w bok) */
const WIDE = 7;

const show = (value: unknown): string => (value === null || value === undefined ? "" : typeof value === "object" ? JSON.stringify(value) : String(value));

/** Wynik zapytania: tabela, a przy wielu kolumnach wiersze jako karty. */
export function ResultTable({ result }: { result: QueryResult }) {
  const t = useT();
  const names = result.columns.map((c) => c.name);
  return (
    <div className="space-y-2" data-testid="query-result">
      <p aria-live="polite" className="text-xs text-muted">
        {result.affected !== undefined && !names.length ? t("svc.query.affected", { count: result.affected }) : t("svc.query.rows", { count: result.row_count })}
        {result.truncated && ` ${t("svc.query.truncated")}`}
      </p>
      {names.length > 0 && names.length <= WIDE && (
        <table className="w-full table-fixed border-collapse text-xs">
          <thead>
            <tr className="border-b border-border text-left text-muted">
              {names.map((n) => (
                <th key={n} scope="col" className="break-words px-2 py-1 font-medium">
                  {n}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.rows.map((r, i) => (
              <tr key={i} className="border-b border-border align-top last:border-0">
                {names.map((n) => (
                  <td key={n} className="break-words px-2 py-1">
                    {show(r[n])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {names.length > WIDE && (
        <ol className="divide-y divide-border">
          {result.rows.map((r, i) => (
            <li key={i} className="py-2">
              <dl className="grid gap-x-4 gap-y-1 text-xs sm:grid-cols-2 lg:grid-cols-3">
                {names.map((n) => (
                  <div key={n} className="flex min-w-0 gap-2">
                    <dt className="shrink-0 text-muted">{n}</dt>
                    <dd className="min-w-0 break-words">{show(r[n])}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
