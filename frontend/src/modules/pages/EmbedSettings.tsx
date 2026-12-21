// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, ChoiceField, ChoiceList, InputField, PickerDialog, Segmented, Switch, TextArea, type Choice, type PickerSource } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Group, Labeled } from "./ChartSettings";
import { FieldsField, type FieldInfo } from "./FieldsField";
import { EMBED_DEFAULTS, FORM_MODES, type Component, type FormMode } from "./pagesApi";

type Patch = (patch: Partial<Component>) => void;

export interface LayoutInfo {
  key: string;
  name: string;
  default: boolean;
}

const layoutCache = new Map<string, Promise<LayoutInfo[]>>();

/** Nazwane układy rekordu obiektu (pobierane raz na obiekt). */
export function useLayouts(objectId: string | null): LayoutInfo[] {
  const [layouts, setLayouts] = useState<LayoutInfo[]>([]);
  useEffect(() => {
    if (!objectId) return setLayouts([]);
    let stop = false;
    if (!layoutCache.has(objectId)) layoutCache.set(objectId, api<{ layouts?: LayoutInfo[] }>(`/objects/${objectId}`).then((o) => o.layouts ?? [], () => []));
    void layoutCache.get(objectId)?.then((l) => !stop && setLayouts(l));
    return () => void (stop = true);
  }, [objectId]);
  return layouts;
}

/** Wybór układu rekordu: domyślny obiektu albo nazwany. Bez układów obiektu pole znika. */
export function LayoutField({ objectId, value, onChange }: { objectId: string | null; value: string; onChange: (layout: string) => void }) {
  const t = useT();
  const layouts = useLayouts(objectId);
  if (layouts.length === 0 && !value) return null;
  const choices: Choice[] = [{ value: "", label: t("pages.c.layout_default") }, ...layouts.map((l) => ({ value: l.key, label: l.default ? `${l.name} (${t("obj.layout.default")})` : l.name }))];
  return (
    <Labeled label={t("pages.c.layout")}>
      <ChoiceField modal label={t("pages.c.layout")} value={value} onChange={onChange} choices={choices} />
    </Labeled>
  );
}

interface AgentItem {
  id: string;
  name: string;
  role?: string;
}
const AGENTS: PickerSource<AgentItem> = { path: "/agents", folderScope: "agents", toItem: (a) => ({ id: a.id, label: a.name, detail: a.role }) };

/** Wybór agenta w oknie z szukaniem i folderami (agentów bywa dużo). */
function AgentPicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  useEffect(() => {
    if (!value) return setName("");
    api<{ items: AgentItem[] }>(`/agents?ids=${encodeURIComponent(value)}`).then(
      (r) => setName(r.items[0]?.name ?? value),
      () => setName(value),
    );
  }, [value]);
  const label = t("pages.c.agent");
  return (
    <Labeled label={label}>
      <div className="flex items-center gap-1">
        <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
          <Bot size={14} aria-hidden className="shrink-0" />
          <span className="min-w-0 whitespace-normal break-words">{value ? name || "…" : t("pages.c.agent_pick")}</span>
        </Button>
        {value && (
          <Button variant="ghost" aria-label={`${t("pages.c.agent_clear")}: ${label}`} onClick={() => onChange("")}>
            <X size={14} aria-hidden />
          </Button>
        )}
      </div>
      <PickerDialog
        open={open}
        onOpenChange={setOpen}
        title={label}
        source={AGENTS}
        render={(rows) => (
          <ChoiceList
            label={label}
            value={value}
            choices={rows.map((a) => ({ value: a.id, label: a.name, detail: a.role }))}
            onChange={(id) => {
              onChange(id);
              setOpen(false);
            }}
          />
        )}
      />
    </Labeled>
  );
}

/** Ustawienia czatu z agentem: agent, powitanie, wysokość i historia rozmów. */
export function ChatSettings({ c, onChange }: { c: Component; onChange: Patch }) {
  const t = useT();
  const v = { ...EMBED_DEFAULTS, ...c };
  // wysokość jako tekst: pole da się wyczyścić i wpisać od nowa, do zapisu trafia tylko liczba z zakresu
  const [height, setHeight] = useState(String(v.height));
  const inRange = (n: number) => n >= 240 && n <= 1200;
  return (
    <>
      <AgentPicker value={v.agent_id} onChange={(agent_id) => onChange({ agent_id })} />
      <TextArea label={t("pages.c.greeting")} value={v.greeting} onChange={(greeting) => onChange({ greeting: greeting.slice(0, 2000) })} rows={2} />
      <div className="flex flex-wrap items-end gap-4">
        <InputField
          className="w-40"
          type="number"
          min={240}
          max={1200}
          label={t("pages.c.height")}
          value={height}
          error={inRange(Math.round(Number(height))) ? null : t("pages.c.height_range")}
          onChange={(x) => {
            setHeight(x);
            if (inRange(Math.round(Number(x)))) onChange({ height: Math.round(Number(x)) });
          }}
        />
        <Switch checked={v.show_history} onChange={(show_history) => onChange({ show_history })} label={t("pages.c.show_history")} />
      </div>
    </>
  );
}

/** Ustawienia formularza: tryb, rekord do edycji, pola (układ albo wybór), napis na przycisku i komunikat po zapisie. */
export function FormSettings({ c, fields, params, onChange }: { c: Component; fields: FieldInfo[]; params: string[]; onChange: Patch }) {
  const t = useT();
  const v = { ...EMBED_DEFAULTS, ...c };
  const all: Choice[] = fields.map((f) => ({ value: f.key, label: f.label }));
  return (
    <>
      <Group title={t("pages.c.data")}>
        <Labeled label={t("pages.c.form_mode")}>
          <Segmented<FormMode> label={t("pages.c.form_mode")} value={v.form_mode} onChange={(form_mode) => onChange({ form_mode, ...(form_mode === "create" ? { param: "", key_field: "" } : {}) })} options={FORM_MODES.map((m) => ({ value: m, label: t(`pages.form_mode.${m}`) }))} />
        </Labeled>
        {v.form_mode === "edit" && (
          <>
            <Labeled label={t("pages.c.form_record")}>
              <ChoiceList label={t("pages.c.form_record")} value={v.param} onChange={(param) => onChange({ param, key_field: param ? v.key_field : "" })} choices={[{ value: "", label: t("pages.c.form_record_pick") }, ...params.map((p) => ({ value: p, label: t("pages.c.form_record_param", { name: p }) }))]} />
            </Labeled>
            {v.param && (
              <Labeled label={t("pages.c.key_field")}>
                <ChoiceField modal label={t("pages.c.key_field")} value={v.key_field || null} onChange={(key_field) => onChange({ key_field })} choices={all} />
              </Labeled>
            )}
          </>
        )}
      </Group>
      <Group title={t("pages.c.form_fields")}>
        <LayoutField objectId={c.object_id} value={v.layout} onChange={(layout) => onChange({ layout })} />
        {!v.layout && <FieldsField label={t("pages.c.form_fields")} empty={t("pages.c.form_fields_all")} fields={fields} value={c.columns} onChange={(columns) => onChange({ columns })} />}
      </Group>
      <Group title={t("pages.c.look")}>
        <InputField label={t("pages.c.submit_label")} placeholder={t(v.form_mode === "edit" ? "pages.form.save" : "pages.form.create")} value={v.submit_label} onChange={(submit_label) => onChange({ submit_label: submit_label.slice(0, 60) })} />
        <InputField label={t("pages.c.success_text")} placeholder={t(v.form_mode === "edit" ? "pages.form.saved" : "pages.form.created")} value={v.success_text} onChange={(success_text) => onChange({ success_text: success_text.slice(0, 300) })} />
      </Group>
    </>
  );
}
