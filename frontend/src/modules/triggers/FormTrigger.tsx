// SPDX-License-Identifier: LicenseRef-ABPM
import { ExternalLink } from "lucide-react";
import { useEffect, useState } from "react";
import { Card, ChoiceField, InputField, LinkButton, PickerChoiceField, RichTextField, Segmented, type PickerSource } from "@/modules/design_system";
import { allFields, cleanForm, emptyForm, FormBuilder, isInput, type Form, type FieldType } from "@/modules/forms";
import { Origins } from "@/modules/pages/PublicLink";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** Pola, które człowiek może wypełnić na stronie publicznej (serwer odrzuca resztę). */
export const PUBLIC_FIELDS: FieldType[] = ["text", "textarea", "number", "date", "boolean", "choice", "multi", "spacer", "info", "image"];

/** Pod czym usługa jest wystawiona: strona z formularzem, API (REST z opisem OpenAPI) albo oba. */
export type FormChannels = "form" | "api" | "both";

/** Wygląd strony publicznej: morze z ośmiornicą albo zwykła strona. */
export type FormTheme = "ocean" | "plain";

/** Tryb rozmowy: kolejne pytania w tym samym formularzu, każde z całą dotychczasową rozmową. */
export interface FormConversation {
  enabled: boolean;
  max_turns: number;
  /** pole, które jako jedyne wypełnia się w kolejnych pytaniach (puste = cały formularz) */
  followup_field: string;
  /** parametr procesu, który dostaje treść rozmowy (puste = tylko w treści zadania) */
  history_param: string;
  manual_message: string;
}

/** Kto może wypełnić formularz: każdy z linkiem, zalogowany w XBPM albo gość z kodem jednorazowym. */
export type FormAccess = "open" | "login" | "guest";
/** Pola zalogowanego gościa, które można przypisać do parametrów procesu. */
const GUEST_FIELDS = ["_guest.email", "_guest.name", "_guest.record_id"] as const;

export interface FormTriggerState {
  channels: FormChannels;
  form: Form;
  process_id: string;
  mapping: Record<string, string>;
  access: FormAccess;
  login_required: boolean;
  /** strony (schemat://host), których skrypty mogą wołać API formularza z przeglądarki (CORS) */
  origins: string;
  intro: string;
  done_message: string;
  theme: FormTheme;
  conversation: FormConversation;
  /** własne nazwy pól w JSON przyjmowanym przez API (klucz pola → nazwa) */
  json_keys: Record<string, string>;
}

export const formState = (config?: Partial<Omit<FormTriggerState, "origins" | "conversation">> & { origins?: string | string[]; conversation?: Partial<FormConversation> } | null): FormTriggerState => ({
  // nowa usługa od razu ma oba, zapisana wcześniej bez wyboru to sam formularz
  channels: config ? (config.channels ?? "form") : "both",
  form: config?.form ?? emptyForm(),
  process_id: config?.process_id ?? "",
  mapping: config?.mapping ?? {},
  json_keys: config?.json_keys ?? {},
  access: config?.access ?? (config?.login_required ? "login" : "open"),
  login_required: config?.login_required ?? false,
  origins: Array.isArray(config?.origins) ? config.origins.join(", ") : (config?.origins ?? ""),
  intro: config?.intro ?? "",
  done_message: config?.done_message ?? "",
  theme: config?.theme === "plain" ? "plain" : "ocean",
  conversation: {
    enabled: config?.conversation?.enabled ?? false,
    max_turns: config?.conversation?.max_turns ?? 10,
    followup_field: config?.conversation?.followup_field ?? "",
    history_param: config?.conversation?.history_param ?? "",
    manual_message: config?.conversation?.manual_message ?? "",
  },
});

/** Konfiguracja do zapisu. Pola spoza `savedKeys` (dodane w tej sesji) dostają klucz z etykiety, a mapowanie,
 *  pole rozmowy i nazwy w JSON idą za polem. Ustawienia usuniętych pól odpadają. */
export function formConfig(state: FormTriggerState, savedKeys?: ReadonlySet<string>): FormTriggerState {
  const form = cleanForm(state.form, savedKeys);
  const after = allFields(form);
  const renamed = new Map(allFields(state.form).map((f, i) => [f.key, after[i]?.key ?? f.key]));
  const keys = new Set(after.filter(isInput).map((f) => f.key));
  const access: FormAccess = state.channels === "api" ? "open" : state.access;
  const now = (key: string) => {
    if (access === "guest" && (GUEST_FIELDS as readonly string[]).includes(key)) return key;
    return keys.has(renamed.get(key) ?? "") ? (renamed.get(key) as string) : "";
  };
  const chat = state.conversation;
  const conversation = { ...chat, enabled: chat.enabled && state.channels !== "api", followup_field: now(chat.followup_field) };
  const mapping = Object.fromEntries(Object.entries(state.mapping).flatMap(([param, field]) => (now(field) ? [[param, now(field)]] : [])));
  const json_keys = Object.fromEntries(Object.entries(state.json_keys).flatMap(([field, name]) => (now(field) && name.trim() ? [[now(field), name.trim()]] : [])));
  return { ...state, form, conversation, mapping, json_keys, access, login_required: access === "login" };
}

interface ProcessItem {
  id: string;
  name: string;
  folder_id?: string | null;
}
const PROCESS_SOURCE: PickerSource<ProcessItem> = { path: "/processes", folderScope: "processes", toItem: (p) => ({ id: p.id, label: p.name, folder_id: p.folder_id }) };

/** Parametry wejściowe wybranego procesu (z definicji procesu, bez rekordów i tabel, których formularz nie wypełni). */
function useProcessInputs(processId: string) {
  const [state, setState] = useState<{ id: string; name: string; inputs: { key: string; label: string }[] } | null>(null);
  useEffect(() => {
    if (!processId) {
      setState(null);
      return;
    }
    let live = true;
    api<{ name: string; spec: { inputs?: Form } }>(`/processes/${processId}`).then(
      (p) => {
        if (!live) return;
        const fields = allFields(p.spec.inputs ?? emptyForm()).filter((f) => isInput(f) && f.type !== "record" && f.type !== "table");
        setState({ id: processId, name: p.name, inputs: fields.map((f) => ({ key: f.key, label: f.label })) });
      },
      () => live && setState(null),
    );
    return () => {
      live = false;
    };
  }, [processId]);
  return state?.id === processId ? state : null;
}

/** Proces, który uruchamia formularz (osobna sekcja z odnośnikiem), a w niej podsekcje z mapowaniem pól na jego parametry. `warning` mówi,
 *  dlaczego zapisany proces teraz nie wystartuje. */
export function FormTriggerProcess({ value, onChange, error, warning }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void; error?: string; warning?: string }) {
  const t = useT();
  const process = useProcessInputs(value.process_id);
  const fields = allFields(value.form).filter(isInput);
  const set = (patch: Partial<FormTriggerState>) => onChange({ ...value, ...patch });
  return (
    <Card title={t("trigger.form.process")} collapseKey="trigger.form.process" invalid={error ? [error] : undefined}>
      <div className="flex items-center gap-1">
        <PickerChoiceField label={t("trigger.form.process")} labelHidden source={PROCESS_SOURCE} value={value.process_id || null} currentLabel={process?.name} onChange={(id) => set({ process_id: id, mapping: {} })} modalOnly />
        {process && (
          <LinkButton to={`/processes/${process.id}`} variant="ghost" aria-label={t("trigger.form.open_process")} title={t("trigger.form.open_process")}>
            <ExternalLink size={14} aria-hidden />
          </LinkButton>
        )}
      </div>
      {warning && <p className="text-sm text-warning">{warning}</p>}
      {process && value.conversation.enabled && value.channels !== "api" && (
        <Card title={t("trigger.form.chat_history")} collapseKey="trigger.form.chat_history">
          <ChoiceField
            label={t("trigger.form.chat_history")}
            choices={[{ value: "", label: t("trigger.form.chat_history_none") }, ...process.inputs.map((p) => ({ value: p.key, label: p.label || p.key }))]}
            value={value.conversation.history_param}
            onChange={(history_param) => set({ conversation: { ...value.conversation, history_param } })}
          />
        </Card>
      )}
      {process && process.inputs.length > 0 && (
        <Card title={t("trigger.form.mapping")} info={t("trigger.form.mapping_hint")} collapseKey="trigger.form.mapping">
          <table aria-label={t("trigger.form.mapping")} className="w-full table-fixed text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted">
                <th scope="col" className="py-1.5 pr-3 font-medium">{t("trigger.form.col_param")}</th>
                <th scope="col" className="py-1.5 font-medium">{t("trigger.form.col_field")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {process.inputs.map((param) => {
                const same = fields.find((f) => f.key === param.key)?.label;
                const guest = value.access === "guest" && value.channels !== "api" ? GUEST_FIELDS.map((key) => ({ value: key, label: t(`trigger.form.${key.replace("_guest.", "guest_")}`) })) : [];
                const choices = [{ value: "", label: same ? t("trigger.form.same_key", { name: same }) : t("trigger.form.not_filled") }, ...fields.map((f) => ({ value: f.key, label: f.label })), ...guest];
                return (
                  <tr key={param.key}>
                    <th scope="row" className="break-words py-2 pr-3 text-left font-normal">{param.label || param.key}</th>
                    <td className="py-2">
                      <ChoiceField
                        label={t("trigger.form.param_field", { name: param.label || param.key })}
                        modal
                        choices={choices}
                        value={value.mapping[param.key] ?? ""}
                        onChange={(field) => {
                          const rest = Object.fromEntries(Object.entries(value.mapping).filter(([key]) => key !== param.key));
                          set({ mapping: field ? { ...rest, [param.key]: field } : rest });
                        }}
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}
    </Card>
  );
}

/** Pod czym formularz jest wystawiony i kto ma do niego dostęp (na górze „Konfiguracji”). */
export function FormAccessFields({ value, onChange, access, onAccess }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void; /** ograniczony dostęp: strona wymaga logowania albo kodu, a API autoryzacji */ access: FormAccess; onAccess: (access: FormAccess) => void }) {
  const t = useT();
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2">
      <Segmented<FormChannels>
        label={t("trigger.form.channels")}
        value={value.channels}
        onChange={(channels) => onChange({ ...value, channels })}
        options={[
          { value: "both", label: t("trigger.form.channels.both") },
          { value: "form", label: t("trigger.form.channels.form") },
          { value: "api", label: t("trigger.form.channels.api") },
        ]}
      />
      <Segmented<FormAccess>
        label={t("trigger.form.access")}
        value={access}
        onChange={onAccess}
        options={[
          { value: "open", label: t("trigger.form.access.open") },
          { value: "login", label: t("trigger.form.access.login") },
          // gość loguje się na stronie, więc samo API go nie ma
          ...(value.channels !== "api" ? [{ value: "guest" as const, label: t("trigger.form.access.guest") }] : []),
        ]}
      />
    </div>
  );
}

/** Ustawienia strony i API formularza: strony CORS i sposób uzupełniania z komunikatami. */
export function FormTriggerFields({ value, onChange, serviceId }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void; /** zapisana usługa: komunikat po wysłaniu można wpisać w innych językach */ serviceId?: string }) {
  const t = useT();
  const set = (patch: Partial<FormTriggerState>) => onChange({ ...value, ...patch });
  return (
    <div className="space-y-4">
      {value.channels !== "form" && (
        <Card title={t("trigger.form.origins")} collapseKey="trigger.form.origins">
          <Origins label={t("trigger.form.origins")} value={value.origins.split(/[\s,]+/).filter(Boolean)} onChange={(origins) => set({ origins: origins.join(", ") })} />
        </Card>
      )}
      {value.channels !== "api" && (
        <Card title={t("trigger.form.chat")} collapseKey="trigger.form.chat">
          <FormConversationFields value={value} onChange={onChange} />
          {!value.conversation.enabled && <RichTextField label={t("trigger.form.intro")} translateRef={serviceId ? `trigger:${serviceId}:intro` : undefined} value={value.intro} onChange={(intro) => set({ intro })} minRows={2} />}
          {!value.conversation.enabled && <InputField label={t("trigger.form.done")} translateRef={serviceId ? `trigger:${serviceId}:done` : undefined} value={value.done_message} onChange={(done_message) => set({ done_message })} placeholder={t("trigger.form.done_placeholder")} />}
        </Card>
      )}
    </div>
  );
}

/** Wygląd strony publicznej z podpisem (w „Podstawowych informacjach”). */
export function FormThemeField({ value, onChange }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void }) {
  const t = useT();
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">{t("trigger.form.theme")}</span>
      <Segmented<FormTheme>
        label={t("trigger.form.theme")}
        value={value.theme}
        onChange={(theme) => onChange({ ...value, theme })}
        options={[
          { value: "ocean", label: t("trigger.form.theme.ocean") },
          { value: "plain", label: t("trigger.form.theme.plain") },
        ]}
      />
    </div>
  );
}

/** Pola formularza: kreator z paletą ograniczoną do tego, co da się wypełnić na stronie publicznej. */
export function FormTriggerBuilder({ value, onChange, serviceId }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void; serviceId?: string }) {
  const t = useT();
  const names = allFields(value.form).filter(isInput).map((f) => [f.key, value.json_keys[f.key]?.trim() || f.key] as const);
  const jsonKey = (field: { key: string }) => {
    const own = value.json_keys[field.key]?.trim() || field.key;
    return (
      <InputField
        label={t("trigger.form.json_key")}
        value={value.json_keys[field.key] ?? ""}
        placeholder={field.key}
        onChange={(name) => onChange({ ...value, json_keys: { ...value.json_keys, [field.key]: name } })}
        error={names.some(([key, name]) => key !== field.key && name === own) ? t("trigger.form.json_key_taken") : undefined}
      />
    );
  };
  return (
    <Card title={t("trigger.kind.form")} collapseKey="trigger.form.builder">
      <FormBuilder translateScope={serviceId ? `trigger:${serviceId}` : undefined} form={value.form} onChange={(form) => onChange({ ...value, form })} allowed={PUBLIC_FIELDS} extra={value.channels === "form" ? undefined : jsonKey} />
    </Card>
  );
}


/** Rozmowa: włączenie, limit pytań, pole kolejnych pytań i komunikat o kontakcie ręcznym. */
function FormConversationFields({ value, onChange }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void }) {
  const t = useT();
  const chat = value.conversation;
  const set = (patch: Partial<FormConversation>) => onChange({ ...value, conversation: { ...chat, ...patch } });
  const texts = allFields(value.form).filter((f) => f.type === "text" || f.type === "textarea");
  return (
    <div className="space-y-4">
      <Segmented<"off" | "on">
        label={t("trigger.form.chat")}
        value={chat.enabled ? "on" : "off"}
        onChange={(v) => set({ enabled: v === "on" })}
        options={[
          { value: "off", label: t("trigger.form.chat.off") },
          { value: "on", label: t("trigger.form.chat.on") },
        ]}
      />
      {chat.enabled && (
        <>
          <p className="text-xs text-muted">{t("trigger.form.chat_hint")}</p>
          <InputField
            label={t("trigger.form.chat_turns")}
            type="number"
            min={0}
            max={50}
            value={String(chat.max_turns)}
            onChange={(v) => set({ max_turns: Math.max(0, Math.min(50, Number.parseInt(v, 10) || 0)) })}
          />
          <ChoiceField
            label={t("trigger.form.chat_followup")}
            choices={[{ value: "", label: t("trigger.form.chat_followup_all") }, ...texts.map((f) => ({ value: f.key, label: f.label }))]}
            value={chat.followup_field}
            onChange={(followup_field) => set({ followup_field })}
          />
          <p className="text-xs text-muted">{t("trigger.form.chat_followup_hint")}</p>
          <InputField label={t("trigger.form.chat_manual")} value={chat.manual_message} onChange={(manual_message) => set({ manual_message })} placeholder={t("trigger.form.chat_manual_placeholder")} />
        </>
      )}
    </div>
  );
}
