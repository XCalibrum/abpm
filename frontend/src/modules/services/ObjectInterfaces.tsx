// SPDX-License-Identifier: LicenseRef-ABPM
import { Boxes, CheckCircle2, Pencil, Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Alert, Button, Card, ConfirmDialog, Editing } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { say } from "./connectors";
import type { ObjectInterface, ObjectMethod } from "./interfaces";
import type { ServiceItem } from "./servicesApi";

/** Interfejsy obiektów zewnętrznych usługi pod listą operacji: gotowe i te, którym czegoś brakuje. */
export function ObjectInterfaces({ svc, methods, onEdit, onSaved }: { svc: ServiceItem; methods: ObjectMethod[]; onEdit: (edited: ObjectInterface) => void; onSaved: () => void }) {
  const t = useT();
  const locale = useLocale();
  const [removing, setRemoving] = useState<ObjectInterface | null>(null);
  const [error, setError] = useState<string | null>(null);
  const items = svc.interfaces ?? [];
  if (!items.length) return null;
  const nameOf = (key: string) => (key === "key" ? t("svc.iface.key") : say(methods.find((m) => m.key === key)?.label, locale) || key);
  const remove = async () => {
    try {
      await api(`/services/${svc.id}/interfaces/${removing!.id}`, { method: "DELETE" });
      setError(null);
      onSaved();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setRemoving(null);
    }
  };
  return (
    <div className="border-t border-border p-4">
      <Card title={t("svc.iface.list")} icon={Boxes} info={t("svc.iface.intro")} collapseKey="service.interfaces" flush>
        {error && <Alert>{error}</Alert>}
        <ul className="divide-y divide-border">
          {items.map((i) => (
            <li key={i.id} className="flex items-center gap-3 px-3 py-2">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm">{i.name}</p>
                {!i.ready && <p className="text-xs text-muted">{t("svc.iface.missing", { names: Object.keys(i.problems).map(nameOf).join(", ") })}</p>}
              </div>
              <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${i.ready ? "border-success/50 bg-success/10 text-success" : "border-warning/50 bg-warning/10 text-warning"}`}>
                {i.ready ? <CheckCircle2 size={12} aria-hidden /> : <TriangleAlert size={12} aria-hidden />}
                {t(i.ready ? "svc.iface.ready" : "svc.iface.incomplete")}
              </span>
              <Editing>
                <Button variant="ghost" aria-label={t("svc.iface.edit", { name: i.name })} onClick={() => onEdit(i)}>
                  <Pencil size={14} aria-hidden />
                </Button>
              </Editing>
              <Editing>
                <Button variant="ghost" aria-label={t("svc.iface.remove", { name: i.name })} onClick={() => setRemoving(i)}>
                  <Trash2 size={14} aria-hidden />
                </Button>
              </Editing>
            </li>
          ))}
        </ul>
      </Card>
      <ConfirmDialog open={!!removing} onOpenChange={(open) => !open && setRemoving(null)} title={t("svc.iface.remove_title")} message={t("svc.iface.remove_confirm", { name: removing?.name ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </div>
  );
}
