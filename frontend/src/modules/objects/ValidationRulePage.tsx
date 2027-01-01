// SPDX-License-Identifier: LicenseRef-ABPM
/** Reguła walidacji (`/config/objects/:objectId/rules/_new|:ruleKey`): warunek błędu, komunikat i pole. */
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Card, ChoiceField, emptyFilter, FilterBuilder, FormPage, InputField, pruneFilter, Segmented, Switch, TextArea, useReadOnly } from "@/modules/design_system";
import { PresenceMark, SyncNotice, useTouched, useVersioned } from "@/modules/presence";
import { useAdvancedView } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { useT } from "@/shared/i18n";
import { useFilterValues } from "./filterValues";
import { checkFormula, saveRules, useRuleOwner, type RuleOwner, type ValidationRule } from "./validationRules";

const NEW = "_new";
const EMPTY: ValidationRule = { key: "", name: "", formula: "", message: "", field: "", active: true };
const CHIP = "rounded-md border border-border bg-raised px-2 py-1 font-mono text-xs hover:border-accent";

export function ValidationRulePage() {
  const { objectId = "", ruleKey = NEW } = useParams();
  return <RuleEditor key={`${objectId}/${ruleKey}`} objectId={objectId} ruleKey={ruleKey} />;
}

function RuleEditor({ objectId, ruleKey }: { objectId: string; ruleKey: string }) {
  const t = useT();
  const navigate = useNavigate();
  const readOnly = useReadOnly();
  const { object, setObject, error: loadError } = useRuleOwner(objectId);
  const [rule, setRule] = useState<ValidationRule | null>(null);
  const [problem, setProblem] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const creating = ruleKey === NEW;
  /** lista reguł z ostatniego zapisu (na ekranie zostaje ta z wczytania) */
  const written = useRef<ValidationRule[] | null>(null);
  const back = `/config/objects/${objectId}`;
  const touched = useTouched();
  const adopt = useCallback(
    (fresh: RuleOwner) => {
      touched.reset();
      setErrors([]);
      written.current = null;
      setObject(fresh);
    },
    [setObject, touched],
  );
  const sync = useVersioned<RuleOwner>({ kind: "object", id: objectId, load: () => api<RuleOwner>(`/objects/${objectId}`), revision: (o) => o.rules_revision, adopt, dirty: touched.dirty, onError: (message) => setErrors([message]) });
  const { seen } = sync;

  useEffect(() => {
    if (!object) return;
    seen(object);
    const found = (object.rules ?? []).find((r) => r.key === ruleKey);
    if (!creating && !found) return setErrors([t("obj.rule.missing")]);
    setRule(found ?? EMPTY);
  }, [object, ruleKey, creating, t, seen]);

  const formula = rule?.formula ?? "";
  const { advanced } = useAdvancedView();
  const [wantFormula, setWantFormula] = useState(false);
  const asFormula = wantFormula || !!formula;
  const { renderValue, valueText } = useFilterValues(object?.fields ?? []);
  useEffect(() => {
    if (!formula.trim() || readOnly) return setProblem("");
    let stale = false;
    const timer = setTimeout(() => {
      checkFormula(objectId, formula).then(
        (r) => !stale && setProblem(r.error),
        () => undefined,
      );
    }, 500);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [objectId, formula, readOnly]);

  const set = (change: Partial<ValidationRule>) => setRule((now) => (now ? { ...now, ...change } : now));
  useAssistantForm(
    rule && {
      saves: !creating,
      fields: [
        textField("name", t("obj.rule.name"), rule.name, (v) => set({ name: v }), { required: true }),
        textField("formula", t("obj.rule.formula"), rule.formula, (v) => set({ formula: v }), { required: asFormula }),
        textField("message", t("obj.rule.message"), rule.message, (v) => set({ message: v }), { required: true }),
      ],
    },
  );
  const insert = (text: string) => set({ formula: formula && !/[\s(]$/.test(formula) ? `${formula} ${text}` : `${formula}${text}` });
  const submit = async (list: ValidationRule[] = written.current ?? object?.rules ?? []) => {
    if (!rule) return false;
    if (!rule.name.trim() || !(rule.formula.trim() || (rule.when && pruneFilter(rule.when).items.length)) || !rule.message.trim()) {
      setErrors([t("obj.rule.incomplete")]);
      return false;
    }
    setBusy(true);
    setErrors([]);
    try {
      const found = !creating && list.some((r) => r.key === ruleKey);
      const next = found ? list.map((r) => (r.key === ruleKey ? rule : r)) : [...list, rule];
      const saved = await sync.write((query) => saveRules(objectId, next, query));
      if (!saved) return false;
      written.current = next;
      touched.reset();
      // zostaje na nowej regule: dopiero zapisana ma tłumaczenia komunikatu
      const made = creating ? saved.rules?.at(-1)?.key : undefined;
      if (creating) navigate(made ? `${back}/rules/${made}` : back, { replace: true });
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const overwrite = async () => {
    const fresh = await sync.rebase();
    if (fresh) await submit(fresh.rules ?? []);
  };
  const fields = object?.fields ?? [];

  return (
    <div {...touched.props}>
      <FormPage
        title={creating ? t("obj.rule.new") : rule?.name || "…"}
        crumbs={[{ label: t("nav.objects"), to: "/config/objects" }, { label: object?.name ?? "…", to: back }]}
        cancelTo={back}
        onSubmit={() => submit()}
        autoSave={creating ? undefined : rule}
        submitLabel={creating ? t("agent.create") : undefined}
        busy={busy}
        errors={loadError ? [loadError, ...errors] : errors}
        extraActions={<PresenceMark kind="object" id={objectId} />}
        below={
          rule && asFormula && (
            <Card title={t("obj.rule.insert")} info={t("obj.rule.help")} collapseKey="object.rule.insert">
              <ul className="space-y-2">
                {fields.map((f) => (
                  <li key={f.key} className="flex flex-wrap items-center gap-1.5">
                    <button type="button" disabled={readOnly} className={CHIP} onClick={() => insert(f.key)} aria-label={t("obj.rule.insert_field", { name: f.label })}>
                      {f.record_type ? f.label : f.key}
                    </button>
                    {!f.record_type && <span className="text-xs text-muted">{f.label}</span>}
                    {f.options.map((o) => (
                      <button key={o.key} type="button" disabled={readOnly} className={CHIP} onClick={() => insert(`"${o.key}"`)} aria-label={t("obj.rule.insert_value", { name: o.label })} title={o.label}>
                        {f.record_type ? o.label : <>&quot;{o.key}&quot;</>}
                      </button>
                    ))}
                  </li>
                ))}
              </ul>
            </Card>
          )
        }
      >
        <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
        {rule && (
          <>
            <InputField label={t("obj.rule.name")} value={rule.name} onChange={(v) => set({ name: v.slice(0, 80) })} required />
            {(advanced || asFormula) && (
              <Segmented<"when" | "formula">
                label={t("obj.rule.how")}
                value={asFormula ? "formula" : "when"}
                onChange={(how) => {
                  if (readOnly) return;
                  setWantFormula(how === "formula");
                  set(how === "formula" ? { when: null } : { formula: "" });
                }}
                options={[
                  { value: "when", label: t("obj.rule.how_when") },
                  { value: "formula", label: t("obj.rule.how_formula") },
                ]}
              />
            )}
            {asFormula ? (
              <TextArea label={t("obj.rule.formula")} value={rule.formula} onChange={(v) => set({ formula: v })} rows={3} mono error={problem || rule.problem || null} placeholder='status == "zamkniete" and blank(powod)' />
            ) : (
              <>
                <FilterBuilder label={t("obj.rule.formula")} fields={fields.filter((f) => f.type !== "file")} value={rule.when ?? emptyFilter()} onChange={(when) => !readOnly && set({ when })} renderValue={renderValue} valueText={valueText} recentKey={objectId} extraOps={["empty", "filled"]} />
                {rule.problem && <p className="text-sm text-danger">{rule.problem}</p>}
              </>
            )}
            <InputField label={t("obj.rule.message")} translateRef={creating ? undefined : `object:${objectId}:rule:${ruleKey}`} value={rule.message} onChange={(v) => set({ message: v.slice(0, 500) })} required />
            <fieldset className="space-y-1">
              <legend className="text-sm text-muted">{t("obj.rule.field")}</legend>
              <ChoiceField label={t("obj.rule.field")} value={rule.field} choices={[{ value: "", label: t("obj.rule.field_none") }, ...fields.map((f) => ({ value: f.key, label: f.label }))]} onChange={(field) => !readOnly && set({ field })} />
            </fieldset>
            <Switch checked={rule.active} onChange={(active) => set({ active })} label={t("obj.rule.active")} />
          </>
        )}
      </FormPage>
    </div>
  );
}
