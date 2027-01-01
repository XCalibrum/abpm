// SPDX-License-Identifier: LicenseRef-ABPM
import { Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, Button, ChoiceList, PickerDialog, ProgressIndicator, type PickerSource } from "@/modules/design_system";
import type { CustomInput, Values } from "@/modules/forms";
import type { ObjectSection } from "@/modules/objects/layout";
import { RecordFields } from "@/modules/objects/RecordFields";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { EMBED_DEFAULTS, type Component } from "./pagesApi";
import { useFormTexts, type PageFormField } from "./pageFormTexts";
import { RefField } from "./RefField";
import { usePageApi } from "./pageApi";

interface FormView {
  object: string;
  mode: "create" | "edit";
  empty?: boolean;
  missing?: boolean;
  pick?: boolean;
  fields?: PageFormField[];
  sections?: ObjectSection[];
  ref_labels?: Record<string, Record<string, string>>;
  record_id?: string | null;
  title?: string;
  values?: Values;
  /** pola przekazane ze strony: pokazane, nie do zmiany */
  fixed?: { key: string; label: string; value: string }[];
  need?: "slot";
}
interface PickItem {
  id: string;
  name: string;
}

/** opcje odwołań nie są pobierane: rekord wybiera się w oknie (`RefField`) */
const NO_OPTIONS = {};
const NONE: never[] = [];

const query = (params: Record<string, string>, extra: Record<string, string> = {}): string => {
  const q = new URLSearchParams({ ...(Object.keys(params).length ? { params: JSON.stringify(params) } : {}), ...extra });
  return q.toString() ? `?${q.toString()}` : "";
};

/**
 * Komponent „Formularz”: nowy rekord albo zmiana rekordu obiektu (wybranego w oknie z szukaniem albo wskazanego filtrem
 * strony). Pola, sekcje i opcje odwołań przychodzą z API strony, więc działa bez dostępu do obiektu.
 */
export function PageForm({ pageId, c, params, label, onSaved }: { pageId: string; c: Component; params: Record<string, string>; label: string; onSaved?: () => void }) {
  const t = useT();
  const cfg = { ...EMBED_DEFAULTS, ...c };
  const base = `${usePageApi().base(pageId)}/components/${c.id}/form`;
  const paramsKey = JSON.stringify(params);
  const [view, setView] = useState<FormView | null>(null);
  const [recordId, setRecordId] = useState("");
  const [values, setValues] = useState<Values>({});
  /** wartości zapisane w rekordzie: od nich zależą dozwolone przejścia */
  const [stored, setStored] = useState<Values>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [picking, setPicking] = useState(false);
  /** zapisana rezerwacja: potwierdzenie zostaje, choć formularz czeka już na następny termin */
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (params._start) setDone(false);
  }, [params._start]);

  /** liczy się tylko ostatnie wczytanie: spóźniona odpowiedź dla starych parametrów nic nie zmienia */
  const wanted = useRef(0);
  const load = useCallback(
    async (id: string) => {
      const turn = ++wanted.current;
      try {
        const v = await api<FormView>(`${base}${query(JSON.parse(paramsKey) as Record<string, string>, id ? { record_id: id } : {})}`);
        if (turn !== wanted.current) return;
        setView(v);
        setValues(v.values ?? {});
        setStored(v.mode === "create" ? {} : (v.values ?? {}));
        setErrors({});
        setError(null);
      } catch (e) {
        if (turn === wanted.current) setError(humanMessage(e));
      }
    },
    [base, paramsKey],
  );
  useEffect(() => {
    setSaved(false);
    void load(recordId);
  }, [load, recordId]);

  const source = useMemo<PickerSource<PickItem>>(() => ({ path: `${base}/records${query(JSON.parse(paramsKey) as Record<string, string>)}`, toItem: (r) => ({ id: r.id, label: r.name }) }), [base, paramsKey]);

  const target = view?.record_id ?? null;
  const texts = useFormTexts(pageId, c.id, c.object_id, view?.fields ?? NONE, view?.sections ?? NONE);
  const custom: Record<string, CustomInput> = Object.fromEntries(
    texts.fields
      .filter((f) => f.type === "reference")
      .map((f): [string, CustomInput] => [
        f.key,
        ({ value, onChange, error: bad }) => (
          <RefField
            path={`${base}/refs/${f.key}${query(params, target ? { record_id: target } : {})}`}
            label={f.label}
            required={f.required}
            value={String(value ?? "")}
            known={view?.ref_labels?.[f.key]?.[String(value ?? "")]}
            onChange={onChange}
            error={bad}
            help={f.help}
          />
        ),
      ]),
  );
  const submit = async () => {
    if (!view || busy) return;
    setBusy(true);
    setSaved(false);
    setError(null);
    setErrors({});
    try {
      const keys = new Set((view.fields ?? []).map((f) => f.key));
      const data = Object.fromEntries(Object.entries(values).filter(([k]) => keys.has(k)));
      const q = query(params);
      if (view.mode === "create") {
        await api(`${base}${q}`, { method: "POST", body: { data } });
        setValues({});
        setDone(true);
      } else if (target) {
        await api(`${base}/${target}${q}`, { method: "PUT", body: { data } });
        setStored(values);
      }
      setSaved(true);
      onSaved?.();
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues : [];
      setErrors(Object.fromEntries(issues.map((i) => [(i.path ?? "").replace(/^data\./, ""), i.message])));
      // uwaga do pola, którego nie ma w formularzu (np. zajęty termin z kalendarza), trafia do komunikatu
      const hidden = issues.filter((i) => !view.fields?.some((f) => `data.${f.key}` === i.path)).map((i) => i.message);
      setError(hidden.length ? hidden.join(" ") : humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (!view) return error ? <Alert>{error}</Alert> : <ProgressIndicator active step={t("pages.loading")} />;
  if (view.need === "slot")
    return (
      <div className="xp-form space-y-2">
        {done && (
          <p role="status" className="text-sm text-success">
            {texts.success || cfg.success_text || t("pages.form.booked")}
          </p>
        )}
        <p className="text-sm text-muted">{t("pages.form.need_slot")}</p>
      </div>
    );
  if (view.empty) return <p className="text-sm text-muted">{t(view.missing ? "pages.record_missing" : "pages.record_pick")}</p>;
  const editing = view.mode === "edit";
  return (
    <div className="xp-form space-y-3">
      {view.pick && (
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => setPicking(true)} aria-label={`${t("pages.form.pick")}: ${label}`}>
            <Search size={14} aria-hidden />
            {view.title ?? t("pages.form.pick")}
          </Button>
          <PickerDialog
            open={picking}
            onOpenChange={setPicking}
            title={t("pages.form.pick")}
            source={source}
            render={(rows) => (
              <ChoiceList
                label={t("pages.form.pick")}
                value={recordId}
                choices={rows.map((r) => ({ value: r.id, label: r.name }))}
                onChange={(id) => {
                  setRecordId(id);
                  setPicking(false);
                }}
              />
            )}
          />
        </div>
      )}
      {(!editing || target) && (
        <>
          {!!view.fixed?.length && (
            <dl className="grid gap-x-6 gap-y-2 rounded-md bg-raised px-3 py-2 sm:grid-cols-3">
              {view.fixed.map((f) => (
                <div key={f.key} className="min-w-0">
                  <dt className="text-xs text-muted">{f.label}</dt>
                  <dd className="break-words text-sm font-semibold">{f.value}</dd>
                </div>
              ))}
            </dl>
          )}
          <RecordFields fields={texts.fields} sections={texts.sections} values={values} onChange={setValues} errors={errors} label={label} refOptions={NO_OPTIONS} custom={custom} original={stored} />
          {error && <Alert>{error}</Alert>}
          {saved && (
            <p role="status" className="text-sm text-success">
              {texts.success || cfg.success_text || t(editing ? "pages.form.saved" : "pages.form.created")}
            </p>
          )}
          <div className="flex justify-end">
            <Button variant="primary" busy={busy} onClick={() => void submit()}>
              {texts.submit || cfg.submit_label || t(editing ? "pages.form.save" : "pages.form.create")}
            </Button>
          </div>
        </>
      )}
      {editing && !target && !view.pick && error && <Alert>{error}</Alert>}
    </div>
  );
}
