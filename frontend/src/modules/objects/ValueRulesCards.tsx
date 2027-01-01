// SPDX-License-Identifier: LicenseRef-ABPM
/** Karty edytora obiektu: listy wyboru (przejścia i zależności), typy obiektu i reguły walidacji. */
import { ArrowRightLeft, Check, ListTree, Pencil, Plus, ShieldCheck, Shapes, Trash2, Workflow, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ConfirmDialog, describeFilter, Editing, LinkButton, type FilterGroup } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { useElementLive } from "@/shared/live";
import { useT } from "@/shared/i18n";
import { useFilterValues } from "./filterValues";
import type { ObjectField } from "./ObjectsPage";
import { saveRules, useRuleOwner, type ValidationRule } from "./validationRules";

const ICON_BTN = "grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text";
const ROW = "flex flex-wrap items-center gap-2 rounded-lg border border-border bg-surface px-2 py-1.5 text-sm";

/** Wejście do przejść albo zależności pola. Zdefiniowane wyróżnia ptaszek i kolor. */
export function ValueListLink({ to, icon: Icon, text, label, defined }: { to: string; icon: LucideIcon; text: string; label?: string; defined: boolean }) {
  const t = useT();
  const name = defined ? t("obj.lists.defined", { name: label ?? text }) : label;
  return (
    <LinkButton to={to} variant="ghost" aria-label={name} title={defined ? name : undefined} className={defined ? "bg-accent/10 text-accent" : undefined}>
      {defined ? <Check size={14} aria-hidden /> : <Icon size={14} aria-hidden />}
      {text}
    </LinkButton>
  );
}

/** Przejścia i zależność są częścią pól szkicu, więc karta pokazuje zapisane pola. */
export function ValueListsCard({ objectId, fields }: { objectId: string; fields: ObjectField[] }) {
  const t = useT();
  const lists = fields.filter((f) => f.type === "choice" || f.type === "multi");
  const base = `/config/objects/${objectId}/fields`;
  return (
    <Card title={t("obj.lists")} icon={ListTree} info={t("obj.lists.hint")} collapseKey="object.lists">
      {lists.length === 0 ? (
        <p className="text-sm text-muted">{t("obj.lists.empty")}</p>
      ) : (
        <ul className="space-y-1.5">
          {lists.map((f) => (
              <li key={f.key} className={ROW}>
                <span className="min-w-0 flex-1 break-words font-medium">{f.label}</span>
                {f.type === "choice" && <ValueListLink to={`${base}/${f.key}/flow`} icon={Workflow} text={t("obj.lists.flow")} label={t("obj.lists.flow_of", { name: f.label })} defined={!!f.transitions?.edges.length} />}
                {!f.record_type && <ValueListLink to={`${base}/${f.key}/values`} icon={ArrowRightLeft} text={t("obj.lists.dep")} label={t("obj.lists.dep_of", { name: f.label })} defined={!!f.controlled_by} />}
              </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function RecordTypesCard({ objectId, fields }: { objectId: string; fields: ObjectField[] }) {
  const t = useT();
  const field = fields.find((f) => f.record_type);
  return (
    <Card
      title={t("obj.types.title")}
      icon={Shapes}
      info={t("obj.types.hint")}
      collapseKey="object.types"
      actions={
        <LinkButton to={`/config/objects/${objectId}/types`} variant="ghost">
          {field ? <Pencil size={14} aria-hidden /> : <Plus size={14} aria-hidden />}
          {t(field ? "obj.types.edit" : "obj.types.set_up")}
        </LinkButton>
      }
    >
      {field ? (
        <ul className="flex flex-wrap gap-1.5">
          {field.options.map((o) => (
            <li key={o.key} className="rounded-full border border-border bg-raised px-2.5 py-0.5 text-sm">
              {o.label}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">{t("obj.types.empty")}</p>
      )}
    </Card>
  );
}

export function ValidationRulesCard({ objectId }: { objectId: string }) {
  const t = useT();
  const { object, error, setError, load } = useRuleOwner(objectId);
  const [deleting, setDeleting] = useState<ValidationRule | null>(null);
  useElementLive("object", objectId, load);
  const fields = object?.fields ?? [];
  const { valueText } = useFilterValues(fields);
  const describe = (when: FilterGroup) => describeFilter(when, (k) => fields.find((f) => f.key === k)?.label ?? k, valueText, { and: t("filter.word.and"), or: t("filter.word.or"), contains: t("obj.op.contains"), missing: "", ops: { empty: t("filter.op.empty"), filled: t("filter.op.filled") } });
  const rules = object?.rules ?? [];
  const base = `/config/objects/${objectId}/rules`;
  const remove = async (gone: ValidationRule) => {
    setDeleting(null);
    try {
      await saveRules(objectId, rules.filter((r) => r.key !== gone.key), object?.rules_revision ? `?base=${object.rules_revision}` : "");
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
    load();
  };
  return (
    <Card
      title={t("obj.rules")}
      icon={ShieldCheck}
      info={t("obj.rules.hint")}
      collapseKey="object.rules"
      actions={
        <Editing>
          <LinkButton to={`${base}/_new`} variant="ghost">
            <Plus size={14} aria-hidden />
            {t("obj.rule.add")}
          </LinkButton>
        </Editing>
      }
    >
      {error && <Alert>{error}</Alert>}
      {rules.length === 0 ? (
        <p className="text-sm text-muted">{t("obj.rules.empty")}</p>
      ) : (
        <ul className="space-y-1.5">
          {rules.map((r) => (
            <li key={r.key} className={ROW}>
              <Link to={`${base}/${r.key}`} className="min-w-0 flex-1">
                <span className="block break-words font-medium">
                  {r.name}
                  {!r.active && <span className="ml-2 text-xs font-normal text-muted">{t("obj.rule.off")}</span>}
                </span>
                <span className="block break-words text-xs text-muted">{r.message}</span>
                {r.formula ? (
                  <code className="block break-all font-mono text-xs text-muted">{r.formula}</code>
                ) : (
                  r.when && <span className="block break-words text-xs text-muted">{describe(r.when)}</span>
                )}
                {r.problem && <span className="block text-xs text-danger">{r.problem}</span>}
              </Link>
              <Editing>
                <Link to={`${base}/${r.key}`} aria-label={t("obj.rule.edit", { name: r.name })} title={t("obj.rule.edit", { name: r.name })} className={ICON_BTN}>
                  <Pencil size={14} aria-hidden />
                </Link>
              </Editing>
              <Editing>
                <button type="button" aria-label={t("obj.rule.remove", { name: r.name })} title={t("obj.rule.remove", { name: r.name })} onClick={() => setDeleting(r)} className={`${ICON_BTN} hover:text-danger`}>
                  <Trash2 size={14} aria-hidden />
                </button>
              </Editing>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={t("obj.rule.delete_title")} message={t("obj.rule.delete_confirm", { name: deleting?.name ?? "" })} confirmLabel={t("common.delete")} onConfirm={() => void remove(deleting!)} />
    </Card>
  );
}
