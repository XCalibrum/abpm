// SPDX-License-Identifier: LicenseRef-ABPM
import { Plug } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { External, SourceColumn } from "./external";
import { SourceFields, useService } from "./SourceFields";

/** Karta „Źródło” obiektu zewnętrznego. Zmiana zapisuje się i działa od razu, bez publikacji. */
export function ExternalSourceCard({ objectId, external, columns, onSaved }: { objectId: string; external: External; columns: SourceColumn[]; onSaved: (external: External) => void }) {
  const t = useT();
  const { service, error: missing } = useService(external.service_id);
  const [value, setValue] = useState(external);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setValue(external), [external]);

  const save = async (next: External) => {
    setValue(next);
    setError(null);
    // bez klucza nie wiadomo, który wiersz zmieniać: zapis czeka na wybór kolumny
    if (!next.key.length) return;
    setBusy(true);
    try {
      const saved = await api<{ external: External }>(`/objects/${objectId}/external`, { method: "PUT", body: next });
      onSaved(saved.external);
    } catch (e) {
      setValue(external);
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title={t("obj.ext.title")} icon={Plug} info={t("obj.ext.info")} collapseKey="object.external">
      <div className="space-y-4">
        {missing && <Alert>{missing}</Alert>}
        <ProgressIndicator active={!service && !missing} />
        {service && (
          <>
            <p className="text-sm">
              <span className="text-muted">{t("obj.ext.service")}: </span>
              <Link to={`/config/services/${service.id}`} className="link">
                {service.name}
              </Link>
            </p>
            <SourceFields service={service} value={value} columns={columns} busy={busy} onChange={(next) => void save(next)} />
          </>
        )}
        {error && <Alert>{error}</Alert>}
      </div>
    </Card>
  );
}
