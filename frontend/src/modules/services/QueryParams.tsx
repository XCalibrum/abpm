// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { Button, InputField, Segmented, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { QueryLanguage } from "./connectors";
import { emptyParam, type ParamDraft, type ParamType } from "./paramDraft";

/** Parametry formularza dopasowane do treści: nowe dochodzą, opisane zostają, usunięte z treści znikają. */
export function matchParams(names: string[], drafts: ParamDraft[]): ParamDraft[] {
  const known = new Map(drafts.map((d) => [d.name, d]));
  const next = names.map((name) => known.get(name) ?? { ...emptyParam(), name, location: "bind" as const, required: true });
  return next.length === drafts.length && next.every((d, i) => d === drafts[i]) ? drafts : next;
}

/** Ustawienia parametrów znalezionych w treści zapytania: etykieta, typ, wymagalność i wartość stała. */
export function QueryParamsFields({ language, params, onChange }: { language: QueryLanguage; params: ParamDraft[]; onChange: (next: ParamDraft[]) => void }) {
  const t = useT();
  const types: ParamType[] = language === "json" ? ["string", "number", "integer", "boolean", "array"] : ["string", "number", "integer", "boolean"];
  const update = (index: number, patch: Partial<ParamDraft>) => onChange(params.map((p, i) => (i === index ? { ...p, ...patch } : p)));
  return (
    <>
      {params.map((p, index) => (
        <div key={p.name} className="space-y-3 rounded-md border border-border p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-sm font-medium">{p.name}</span>
            {(p.label || p.description || p.def || p.fixed) && (
              <Button variant="ghost" aria-label={t("svc.query.param_clear", { name: p.name })} onClick={() => update(index, { ...emptyParam(), name: p.name, location: "bind", required: true })}>
                <Trash2 size={14} aria-hidden />
              </Button>
            )}
          </div>
          <InputField label={t("svc.operation.param_label")} value={p.label} placeholder={p.name} onChange={(label) => update(index, { label })} />
          <InputField label={t("svc.operation.param_description")} value={p.description} onChange={(description) => update(index, { description })} />
          <div className="flex flex-col gap-1">
            <span className="text-sm text-muted">{t("svc.operation.param_type")}</span>
            <Segmented<ParamType> label={`${t("svc.operation.param_type")}: ${p.name}`} value={p.type} onChange={(type) => update(index, { type })} options={types.map((value) => ({ value, label: t(`svc.operation.type.${value}`) }))} />
          </div>
          <Switch checked={p.required} onChange={(required) => update(index, { required })} label={t("svc.operation.param_required", { name: p.name })} info={t("svc.query.param_required.info")} />
          <InputField label={t("svc.operation.param_fixed")} value={p.fixed} onChange={(fixed) => update(index, { fixed })} />
        </div>
      ))}
    </>
  );
}
