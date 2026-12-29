// SPDX-License-Identifier: LicenseRef-ABPM
/** Ustawienia nawigacji bez kodu: wybór strony, procesu i skąd proces bierze dane. */
import { X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button, ChoiceField, InputField, PickerChoiceField, Segmented, Switch, type Choice, type PickerSource } from "@/modules/design_system";
import { startableProcessSource, type ProcessDetail } from "@/modules/process_editor/processApi";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Labeled } from "./ChartSettings";
import { BUTTON_ACTIONS, BUTTON_DEFAULTS, RECORD_PARAM, webUrl, type ButtonAction, type Component, type PageSummary } from "./pagesApi";

type Patch = (patch: Partial<Component>) => void;

/** Nazwa wskazanego elementu (także gdy nie ma go na pierwszej stronie wyboru). */
function useName(path: string | null): string | undefined {
  const [found, setFound] = useState<{ path: string; name: string } | null>(null);
  useEffect(() => {
    if (!path) return;
    let stop = false;
    api<{ items?: { name: string }[]; name?: string }>(path).then(
      (r) => !stop && setFound({ path, name: r.items?.[0]?.name ?? r.name ?? "" }),
      () => undefined,
    );
    return () => void (stop = true);
  }, [path]);
  return found && found.path === path ? found.name || undefined : undefined;
}

/** Wybór strony w oknie z szukaniem i stronami, z możliwością usunięcia wyboru. */
export function PageField({ label, value, exclude, onChange }: { label: string; value: string; exclude?: string; onChange: (id: string) => void }) {
  const t = useT();
  const source = useMemo<PickerSource<PageSummary>>(() => ({ path: exclude ? `/pages?exclude=${encodeURIComponent(exclude)}` : "/pages", toItem: (p) => ({ id: p.id, label: p.name, detail: p.description || undefined }) }), [exclude]);
  const name = useName(value ? `/pages?ids=${encodeURIComponent(value)}` : null);
  return (
    <div className="flex min-w-0 flex-wrap items-end gap-1">
      <PickerChoiceField modalOnly label={label} noneLabel={t("pages.c.page_pick")} source={source} value={value || null} currentLabel={name} onChange={onChange} empty={<p className="text-sm text-muted">{t("pages.c.no_pages")}</p>} />
      {value && (
        <Button variant="ghost" aria-label={`${t("pages.c.page_clear")}: ${label}`} onClick={() => onChange("")}>
          <X size={14} aria-hidden />
        </Button>
      )}
    </div>
  );
}

interface Input {
  key: string;
  label: string;
}
const NOT_INPUT = new Set(["spacer", "info", "image", "object"]);

/** Parametry wejściowe procesu (etykiety z formularza startu, bez nazw technicznych w UI). */
function useInputs(processId: string): { name?: string; inputs: Input[] } {
  const [found, setFound] = useState<{ id: string; name: string; inputs: Input[] } | null>(null);
  useEffect(() => {
    if (!processId) return;
    let stop = false;
    api<ProcessDetail>(`/processes/${processId}`).then(
      (p) => !stop && setFound({ id: processId, name: p.name, inputs: (p.spec.inputs?.sections ?? []).flatMap((s) => s.fields).filter((f) => !NOT_INPUT.has(f.type)).map((f) => ({ key: f.key, label: f.label })) }),
      () => undefined,
    );
    return () => void (stop = true);
  }, [processId]);
  return found && found.id === processId ? found : { inputs: [] };
}

function ProcessSettings({ c, params, onChange }: { c: Component; params: string[]; onChange: Patch }) {
  const t = useT();
  const processId = c.process_id ?? "";
  const { name, inputs } = useInputs(processId);
  const mapped = c.process_inputs ?? [];
  const choices: Choice[] = [{ value: "", label: t("pages.c.process_ask") }, { value: RECORD_PARAM, label: t("pages.c.record_link") }, ...params.map((p) => ({ value: p, label: t("pages.c.form_record_param", { name: p }) }))];
  const set = (key: string, param: string) => onChange({ process_inputs: [...mapped.filter((i) => i.key !== key), ...(param ? [{ key, param }] : [])] });
  return (
    <>
      <PickerChoiceField modalOnly label={t("pages.c.process")} noneLabel={t("pages.c.process_pick")} source={startableProcessSource} value={processId || null} currentLabel={name} onChange={(process_id) => onChange({ process_id, process_inputs: [] })} empty={<p className="text-sm text-muted">{t("pages.c.no_process")}</p>} />
      {inputs.length > 0 && (
        <fieldset className="space-y-2">
          <legend className="text-sm font-semibold">{t("pages.c.process_values")}</legend>
          {inputs.map((input) => (
            <Labeled key={input.key} label={input.label}>
              <ChoiceField modal label={input.label} value={mapped.find((i) => i.key === input.key)?.param ?? ""} onChange={(param) => set(input.key, param)} choices={choices} />
            </Labeled>
          ))}
        </fieldset>
      )}
    </>
  );
}

/** Przycisk: otwiera stronę, adres albo uruchamia proces. */
export function ButtonSettings({ c, params, onChange }: { c: Component; params: string[]; onChange: Patch }) {
  const t = useT();
  const v = { ...BUTTON_DEFAULTS, ...c };
  return (
    <>
      <Labeled label={t("pages.c.action")}>
        <Segmented<ButtonAction> label={t("pages.c.action")} value={v.action as ButtonAction} onChange={(action) => onChange({ action, open_page_id: "", url: "", process_id: "", process_inputs: [] })} options={BUTTON_ACTIONS.map((a) => ({ value: a, label: t(`pages.action.${a}`) }))} />
      </Labeled>
      {v.action === "page" && (
        <>
          <PageField label={t("pages.c.target_page")} value={v.open_page_id} onChange={(open_page_id) => onChange({ open_page_id })} />
          <Switch checked={v.pass_params} onChange={(pass_params) => onChange({ pass_params })} label={t("pages.c.pass_params")} />
        </>
      )}
      {v.action === "url" && (
        <>
          <InputField label={t("pages.c.url")} value={v.url} onChange={(url) => onChange({ url: url.trim() })} error={v.url && !webUrl(v.url) ? t("pages.c.url_error") : null} />
          <Switch checked={v.new_tab} onChange={(new_tab) => onChange({ new_tab })} label={t("pages.c.new_tab")} />
        </>
      )}
      {v.action === "process" && <ProcessSettings c={c} params={params} onChange={onChange} />}
    </>
  );
}
