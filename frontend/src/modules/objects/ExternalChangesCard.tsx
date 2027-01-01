// SPDX-License-Identifier: LicenseRef-ABPM
import { Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ChoiceField, ProgressIndicator, useReadOnly } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { External } from "./external";
import type { ObjectField } from "./ObjectsPage";

interface RecordService {
  id: string;
  name: string;
  object_id?: string | null;
}

/** Karta „Wyzwalacz zmian” obiektu zewnętrznego: pole daty zmiany zakłada usługę „Rekord zewnętrzny”, puste ją usuwa. */
export function ExternalChangesCard({ objectId, external, fields, onSaved }: { objectId: string; external: External; fields: ObjectField[]; onSaved: (external: External) => void }) {
  const t = useT();
  const readOnly = useReadOnly();
  const { can } = useCurrentUser();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [service, setService] = useState<RecordService | null>(null);
  const field = external.changed_field ?? "";
  const loadService = useCallback(() => {
    if (!field) return setService(null);
    api<{ items: RecordService[] }>("/trigger-services?kind=record&limit=200").then(
      (r) => setService(r.items.find((s) => s.object_id === objectId) ?? null),
      () => setService(null),
    );
  }, [field, objectId]);
  useEffect(loadService, [loadService]);

  const save = async (changed_field: string) => {
    setBusy(true);
    setError(null);
    try {
      const saved = await api<{ external: External }>(`/objects/${objectId}/external`, { method: "PUT", body: { ...external, changed_field } });
      onSaved(saved.external);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const dates = fields.filter((f) => f.type === "date");
  const choices = [{ value: "", label: t("obj.ext.changes.none") }, ...dates.map((f) => ({ value: f.key, label: f.label, detail: t(`form.date.format.${f.date_format ?? "date"}`) }))];

  return (
    <Card title={t("obj.ext.changes")} icon={Zap} info={t("obj.ext.changes.info")} collapseKey="object.external.changes">
      <div className="space-y-3">
        {dates.length === 0 ? (
          <p className="text-sm text-muted">{t("obj.ext.changes.no_dates")}</p>
        ) : readOnly ? (
          <p className="text-sm">
            <span className="text-muted">{t("obj.ext.changes.field")}: </span>
            {dates.find((f) => f.key === field)?.label ?? t("obj.ext.changes.none")}
          </p>
        ) : (
          <ChoiceField label={t("obj.ext.changes.field")} choices={choices} value={field} onChange={(v) => void save(v)} />
        )}
        <ProgressIndicator active={busy} />
        {field && service && (
          <p className="text-sm">
            <span className="text-muted">{t("obj.ext.changes.service")}: </span>
            {can("trigger.manage") ? (
              <Link to={`/config/triggers/${service.id}`} className="link">
                {service.name}
              </Link>
            ) : (
              service.name
            )}
          </p>
        )}
        {error && <Alert>{error}</Alert>}
      </div>
    </Card>
  );
}
