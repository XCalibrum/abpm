// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot, ClipboardCheck, MessageCircle, Megaphone, PlusCircle, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, ChoiceField, InputField, RichTextField, Switch, TextArea } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { SCREENS, promptParts, type MenuOption, type StepKind } from "./model";
import { TargetPicker } from "./TargetPicker";

/** Krok w edytorze: `uid` istnieje tylko po stronie przeglądarki (klucz listy), `id` nadaje serwer. */
export interface DraftStep {
  uid: string;
  id: string;
  kind: StepKind;
  title: string;
  text: string;
  menu: string;
  item_id: string | null;
  item_name: string;
  on_record: boolean;
  record_id: string | null;
  record_name: string;
  agent_id: string | null;
  agent_name: string;
  prompt: string;
  show_comments: boolean;
  /** Prezentuj: ikona odsłuchu w dymku */
  listen: boolean;
  /** Prezentuj: ekran bez pozycji menu z elementami (np. ustawienia) */
  route: string;
}

export const KIND_ICON: Record<StepKind, LucideIcon> = { create: PlusCircle, verify: ClipboardCheck, talk: MessageCircle, present: Megaphone };

/** Pytanie z kolorowymi fragmentami do uzupełnienia. */
export function PromptPreview({ text }: { text: string }) {
  return (
    <p className="whitespace-pre-wrap break-words rounded-md border border-border bg-raised/50 px-3 py-2 text-sm">
      {promptParts(text).map((p, i) =>
        p.slot ? (
          <mark key={i} className="rounded bg-accent/20 px-1 font-medium text-accent">
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </p>
  );
}

/** Czy jest dodatek z odsłuchem (np. Talker). Bez niego przełącznika w kroku nie ma. */
function useListenInstalled(ask: boolean): boolean {
  const [installed, setInstalled] = useState(false);
  useEffect(() => {
    if (!ask) return;
    let current = true;
    api<{ installed: boolean }>("/guides/listen").then(
      (r) => current && setInstalled(Boolean(r.installed)),
      () => undefined,
    );
    return () => void (current = false);
  }, [ask]);
  return installed;
}

/** Pola kroku (bez ramki i nagłówka): rozwijają się pod bloczkiem na schemacie. */
export function StepFields({ guideId, step, menus, onChange }: { guideId?: string; step: DraftStep; menus: MenuOption[]; onChange: (next: DraftStep) => void }) {
  const t = useT();
  const [picking, setPicking] = useState<"item" | "record" | false>(false);
  const set = (patch: Partial<DraftStep>) => onChange({ ...step, ...patch });
  const menu = menus.find((m) => m.key === step.menu);
  const canListen = useListenInstalled(step.kind === "present");
  const choices = menus.map((m) => ({ value: m.key, label: t(m.label_key) }));
  return (
    <div className="space-y-3">
      <InputField label={t("guides.step.title")} translateRef={guideId && step.id ? `guide:${guideId}:s:${step.id}:title` : undefined} value={step.title} onChange={(title) => set({ title })} required />
      {step.kind === "present" && (
        <ChoiceField
          label={t("guides.step.screen")}
          choices={SCREENS.map((s) => ({ value: s.route, label: t(s.labelKey) }))}
          value={step.menu ? (menu?.route ?? null) : step.route || null}
          buttonLabel={t("guides.step.screen_pick")}
          modal
          onChange={(route) => {
            const found = menus.find((m) => m.route === route);
            set({ route: found ? "" : (route ?? ""), menu: found?.key ?? "", item_id: null, item_name: "" });
          }}
        />
      )}
      {step.kind === "present" && step.menu && (
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => setPicking("item")}>{step.item_id ? t("guides.step.item_change") : t("guides.step.present_item_pick")}</Button>
          {step.item_id && <span className="min-w-0 truncate text-sm font-medium">{step.item_name}</span>}
        </div>
      )}
      {step.kind !== "talk" && step.kind !== "present" && (
        <ChoiceField
          label={t("guides.step.menu")}
          choices={choices}
          value={step.menu || null}
          buttonLabel={t("guides.step.menu_pick")}
          modal
          onChange={(key) => set({ menu: key, item_id: null, item_name: "", on_record: false, record_id: null, record_name: "" })}
        />
      )}
      {step.kind !== "talk" && step.kind !== "present" && step.menu === "objects" && (
        <Switch checked={step.on_record} onChange={(on_record) => set({ on_record, record_id: null, record_name: "", ...(step.kind === "create" ? { item_id: null, item_name: "" } : {}) })} label={t(step.kind === "create" ? "guides.step.on_record_create" : "guides.step.on_record_verify")} />
      )}
      {(step.kind === "verify" || (step.kind === "create" && step.on_record)) && (
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={!step.menu} onClick={() => setPicking("item")}>
            {step.item_id ? t("guides.step.item_change") : t(step.on_record ? "guides.step.object_pick" : "guides.step.item_pick")}
          </Button>
          {step.item_id && <span className="min-w-0 truncate text-sm font-medium">{step.item_name}</span>}
        </div>
      )}
      {step.kind === "verify" && step.on_record && (
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={!step.item_id} onClick={() => setPicking("record")}>
            {step.record_id ? t("guides.step.record_change") : t("guides.step.record_pick")}
          </Button>
          {step.record_id && <span className="min-w-0 truncate text-sm font-medium">{step.record_name}</span>}
        </div>
      )}
      {step.kind === "talk" && (
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => setPicking("item")}>
            <Bot size={14} aria-hidden />
            {step.agent_id ? t("guides.step.agent_change") : t("guides.step.agent_pick")}
          </Button>
          {step.agent_id && <span className="min-w-0 truncate text-sm font-medium">{step.agent_name}</span>}
        </div>
      )}
      {step.kind === "verify" && <Switch checked={!!step.show_comments} onChange={(show_comments) => set({ show_comments })} label={t("guides.step.show_comments")} />}
      <RichTextField translateRef={guideId && step.id ? `guide:${guideId}:s:${step.id}:text` : undefined} label={step.kind === "create" ? t("guides.step.text_create") : step.kind === "verify" ? t("guides.step.text_verify") : step.kind === "present" ? t("guides.step.text_present") : t("guides.step.text_talk")} value={step.text} onChange={(text) => set({ text })} minRows={3} />
      {step.kind === "present" && canListen && <Switch checked={!!step.listen} onChange={(listen) => set({ listen })} label={t("guides.step.listen")} />}
      {step.kind === "talk" && (
        <>
          <TextArea mono assist label={t("guides.step.prompt")} value={step.prompt} onChange={(prompt) => set({ prompt })} rows={4} placeholder={t("guides.step.prompt_placeholder")} />
          {promptParts(step.prompt).some((p) => p.slot) && <PromptPreview text={step.prompt} />}
        </>
      )}
      {picking && (
        <TargetPicker
          menu={step.kind === "talk" ? "agents" : step.menu}
          objectId={picking === "record" ? (step.item_id ?? undefined) : undefined}
          title={step.kind === "talk" ? t("guides.step.agent_pick") : picking === "record" ? t("guides.step.record_pick") : `${menu ? t(menu.label_key) : ""}: ${t("guides.step.item_pick")}`}
          onClose={() => setPicking(false)}
          onPick={(item) => {
            setPicking(false);
            if (step.kind === "talk") set({ agent_id: item.id, agent_name: item.name });
            else if (picking === "record") set({ record_id: item.id, record_name: item.name });
            else set({ item_id: item.id, item_name: item.name, record_id: null, record_name: "" });
          }}
        />
      )}
    </div>
  );
}
