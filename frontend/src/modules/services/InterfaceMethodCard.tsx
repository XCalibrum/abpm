// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, X } from "lucide-react";
import { Button, Card, ChoiceField, InputField, Switch } from "@/modules/design_system";
import { useLocale, useT } from "@/shared/i18n";
import { say } from "./connectors";
import { FILTER_OPS, openParams, type Binding, type Guess, type ObjectMethod, type Paging, type SearchFilter } from "./interfaces";
import type { Operation } from "./servicesApi";

const PAGINGS: Paging[] = ["page", "offset", "cursor", "none"];
const KEYED = ["get", "update", "delete"];

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} className="grid h-8 w-8 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-danger">
      <X size={14} aria-hidden />
    </button>
  );
}

/** Podpisany wybór w oknie. */
function Pick({ label, value, choices, none, onChange }: { label: string; value: string; choices: { value: string; label: string; detail?: string }[]; none?: string; onChange: (v: string) => void }) {
  return (
    <div className="min-w-0 space-y-1">
      <p className="text-sm text-muted">{label}</p>
      <ChoiceField modal label={label} value={value || (none === undefined ? null : "")} choices={none === undefined ? choices : [{ value: "", label: none }, ...choices]} onChange={onChange} />
    </div>
  );
}

/**
 * Jedna metoda interfejsu: operacja usługi, a pod nią to, czego ta metoda potrzebuje (strony, pola wyszukiwania,
 * argument z identyfikatorem). `columns` to pola rekordu znane po próbie listy.
 */
export function InterfaceMethodCard({ method, value, operations, columns, problem, guessOf, onChange }: { method: ObjectMethod; value: Binding; operations: Operation[]; columns: string[]; problem?: string; guessOf: (operation: string) => Guess | undefined; onChange: (next: Binding) => void }) {
  const t = useT();
  const locale = useLocale();
  const label = say(method.label, locale);
  const fitting = operations.filter((o) => o.enabled && !o.query && !o.broker && o.read_only === method.reads);
  const op = operations.find((o) => o.name === value.operation);
  const params = op ? openParams(op) : [];
  const argChoices = params.map((p) => ({ value: p.name, label: p.label || p.name, detail: p.name }));
  const filters = value.filters ?? [];
  const args = value.args ?? {};
  const keyed = KEYED.includes(method.key);
  const used = [value.page_arg, value.size_arg, value.key_arg, ...filters.map((f) => f.arg)];
  // argument, którego nikt nie wypełnia, a bez niego usługa odmówi
  const pathKey = keyed && !value.key_arg ? params.filter((p) => p.location === "path" && !(p.name in args)).at(-1)?.name : undefined;
  const needed = params.filter((p) => p.required && !used.includes(p.name) && p.name !== pathKey && (p.location === "path" || method.reads || method.key === "delete")).map((p) => p.name);
  const shown = [...new Set([...needed, ...Object.keys(args)])];
  const free = argChoices.filter((c) => !shown.includes(c.value) && !used.includes(c.value) && c.value !== pathKey);

  const pick = (operation: string) => {
    const guess = method.paged ? guessOf(operation) : undefined;
    onChange({ operation, ...(guess ? { paging: guess.paging, page_arg: guess.page_arg, size_arg: guess.size_arg, ...(method.filters ? { filters: guess.filters } : {}) } : {}) });
  };
  const setFilter = (at: number, change: Partial<SearchFilter>) => onChange({ ...value, filters: filters.map((f, i) => (i === at ? { ...f, ...change } : f)) });

  return (
    <Card title={label} info={say(method.hint, locale)} collapseKey={`service.interface.${method.key}`} summary={value.unsupported ? t("svc.iface.unsupported_short") : op ? op.title || op.name : t("svc.iface.unassigned")} invalid={problem ? [problem] : undefined}>
      <div className="space-y-4">
        {!value.unsupported && <Pick label={t("svc.iface.operation")} value={value.operation ?? ""} choices={fitting.map((o) => ({ value: o.name, label: o.title || o.name, detail: `${o.method} ${o.path || "/"}` }))} onChange={pick} />}
        {!value.unsupported && fitting.length === 0 && <p className="text-sm text-muted">{t(method.reads ? "svc.iface.no_reads" : "svc.iface.no_writes")}</p>}
        {method.skippable && !op && <Switch checked={!!value.unsupported} onChange={(unsupported) => onChange(unsupported ? { unsupported } : {})} label={t("svc.iface.unsupported")} info={t(`svc.iface.unsupported.${method.reads ? "read" : "write"}`)} />}
        {op && method.paged && (
          <fieldset className="space-y-3">
            <legend className="mb-1 text-sm font-medium">{t("svc.iface.paging")}</legend>
            <ChoiceField label={t("svc.iface.paging")} value={value.paging || null} choices={PAGINGS.map((p) => ({ value: p, label: t(`svc.iface.paging.${p}`) }))} onChange={(paging) => onChange({ ...value, paging: paging as Paging, ...(paging === "none" ? { page_arg: "" } : {}) })} />
            {value.paging && (
              <div className="flex flex-wrap gap-x-6 gap-y-3">
                {value.paging !== "none" && <Pick label={t(`svc.iface.page_arg.${value.paging}`)} value={value.page_arg ?? ""} choices={argChoices} onChange={(page_arg) => onChange({ ...value, page_arg })} />}
                <Pick label={t("svc.iface.size_arg")} value={value.size_arg ?? ""} none={t("svc.iface.size_none")} choices={argChoices} onChange={(size_arg) => onChange({ ...value, size_arg })} />
              </div>
            )}
          </fieldset>
        )}
        {op && method.filters && (
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-medium">{t("svc.iface.filters")}</legend>
            <p className="text-sm text-muted">{t("svc.iface.filters.info")}</p>
            {filters.length > 0 && (
              <ul aria-label={t("svc.iface.filters")} className="divide-y divide-border rounded-md border border-border">
                {filters.map((f, i) => (
                  <li key={i} className="flex items-end gap-3 p-3">
                    <div className="flex min-w-0 flex-1 flex-wrap gap-x-6 gap-y-3">
                      {f.op !== "text" &&
                        (columns.length ? (
                          <Pick label={t("svc.iface.filter.field")} value={f.field} choices={[...new Set([...columns, f.field].filter(Boolean))].map((c) => ({ value: c, label: c, detail: columns.includes(c) ? undefined : t("svc.iface.filter.unknown") }))} onChange={(field) => setFilter(i, { field })} />
                        ) : (
                          <InputField label={t("svc.iface.filter.field")} value={f.field} onChange={(field) => setFilter(i, { field })} />
                        ))}
                      <Pick label={t("svc.iface.filter.op")} value={f.op} choices={FILTER_OPS.map((o) => ({ value: o, label: t(`svc.iface.op.${o}`) }))} onChange={(o) => setFilter(i, { op: o as SearchFilter["op"], ...(o === "text" ? { field: "" } : {}) })} />
                      <Pick label={t("svc.iface.filter.arg")} value={f.arg} choices={argChoices} onChange={(arg) => setFilter(i, { arg })} />
                    </div>
                    <RemoveButton label={t("svc.iface.filter.remove", { name: f.field || f.arg })} onClick={() => onChange({ ...value, filters: filters.filter((_, x) => x !== i) })} />
                  </li>
                ))}
              </ul>
            )}
            <Button onClick={() => onChange({ ...value, filters: [...filters, { field: "", op: "eq", arg: "" }] })}>
              <Plus size={14} aria-hidden />
              {t("svc.iface.filter.add")}
            </Button>
          </fieldset>
        )}
        {op && keyed && <Pick label={t("svc.iface.key_arg")} value={value.key_arg ?? ""} none={t("svc.iface.auto")} choices={argChoices} onChange={(key_arg) => onChange({ ...value, key_arg })} />}
        {op && (shown.length > 0 || free.length > 0) && (
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-medium">{t("svc.iface.args")}</legend>
            {shown.map((name) => (
              <div key={name} className="flex items-end gap-2">
                <div className="min-w-0 flex-1">
                  <InputField label={argChoices.find((c) => c.value === name)?.label ?? name} required={needed.includes(name)} value={String(args[name] ?? "")} onChange={(v) => onChange({ ...value, args: { ...args, [name]: v } })} />
                </div>
                {name in args && <RemoveButton label={t("svc.iface.args.remove", { name })} onClick={() => onChange({ ...value, args: Object.fromEntries(Object.entries(args).filter(([k]) => k !== name)) })} />}
              </div>
            ))}
            {free.length > 0 && <ChoiceField modal label={t("svc.iface.args.add")} buttonLabel={t("svc.iface.args.add")} value={null} choices={free} onChange={(name) => onChange({ ...value, args: { ...args, [name]: "" } })} />}
          </fieldset>
        )}
        {op && method.key !== "delete" && (
          <Card title={t("svc.iface.shape")} info={t("svc.iface.shape.info")} collapseKey="service.interface.shape" summary={value.path || value.body || t("svc.iface.auto")}>
            <div className="space-y-3">
              {method.key !== "update" && <InputField label={t("svc.iface.path")} placeholder="data.items" value={value.path ?? ""} onChange={(path) => onChange({ ...value, path: path.trim() })} />}
              {!method.reads && <InputField label={t("svc.iface.body")} placeholder="customer" value={value.body ?? ""} onChange={(body) => onChange({ ...value, body: body.trim() })} />}
            </div>
          </Card>
        )}
      </div>
    </Card>
  );
}
