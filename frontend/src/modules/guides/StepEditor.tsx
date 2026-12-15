// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowDown, ArrowUp, Bot, ClipboardCheck, MessageCircle, PlusCircle, Trash2, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { Button, Card, ChoiceField, InputField, RichTextField, TextArea } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { promptParts, type MenuOption, type StepKind } from "./model";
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
  agent_id: string | null;
  agent_name: string;
  prompt: string;
}

export const KIND_ICON: Record<StepKind, LucideIcon> = { create: PlusCircle, verify: ClipboardCheck, talk: MessageCircle };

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

export function StepEditor({ step, index, count, menus, onChange, onMove, onRemove }: { step: DraftStep; index: number; count: number; menus: MenuOption[]; onChange: (next: DraftStep) => void; onMove: (by: -1 | 1) => void; onRemove: () => void }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  const Icon = KIND_ICON[step.kind];
  const set = (patch: Partial<DraftStep>) => onChange({ ...step, ...patch });
  const menu = menus.find((m) => m.key === step.menu);
  const choices = menus.map((m) => ({ value: m.key, label: t(m.label_key) }));
  return (
    <Card>
      <div className="flex items-center gap-2">
        <Icon size={18} aria-hidden className="shrink-0 text-accent" />
        <h2 className="min-w-0 flex-1 truncate text-sm font-semibold">{`${index + 1}. ${t(`guides.kind.${step.kind}`)}`}</h2>
        <Button variant="ghost" aria-label={t("guides.step.up")} title={t("guides.step.up")} disabled={index === 0} onClick={() => onMove(-1)}>
          <ArrowUp size={14} aria-hidden />
        </Button>
        <Button variant="ghost" aria-label={t("guides.step.down")} title={t("guides.step.down")} disabled={index === count - 1} onClick={() => onMove(1)}>
          <ArrowDown size={14} aria-hidden />
        </Button>
        <Button variant="ghost" aria-label={t("guides.step.remove")} title={t("guides.step.remove")} onClick={onRemove}>
          <Trash2 size={14} aria-hidden />
        </Button>
      </div>
      <InputField label={t("guides.step.title")} value={step.title} onChange={(title) => set({ title })} required />
      {step.kind !== "talk" && (
        <ChoiceField
          label={t("guides.step.menu")}
          choices={choices}
          value={step.menu || null}
          buttonLabel={t("guides.step.menu_pick")}
          modal
          onChange={(key) => set({ menu: key, item_id: null, item_name: "" })}
        />
      )}
      {step.kind === "verify" && (
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={!step.menu} onClick={() => setPicking(true)}>
            {step.item_id ? t("guides.step.item_change") : t("guides.step.item_pick")}
          </Button>
          {step.item_id && <span className="min-w-0 truncate text-sm font-medium">{step.item_name}</span>}
        </div>
      )}
      {step.kind === "talk" && (
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => setPicking(true)}>
            <Bot size={14} aria-hidden />
            {step.agent_id ? t("guides.step.agent_change") : t("guides.step.agent_pick")}
          </Button>
          {step.agent_id && <span className="min-w-0 truncate text-sm font-medium">{step.agent_name}</span>}
        </div>
      )}
      <RichTextField label={step.kind === "create" ? t("guides.step.text_create") : step.kind === "verify" ? t("guides.step.text_verify") : t("guides.step.text_talk")} value={step.text} onChange={(text) => set({ text })} minRows={3} assist={false} />
      {step.kind === "talk" && (
        <>
          <TextArea label={t("guides.step.prompt")} value={step.prompt} onChange={(prompt) => set({ prompt })} rows={4} placeholder={t("guides.step.prompt_placeholder")} />
          {promptParts(step.prompt).some((p) => p.slot) && <PromptPreview text={step.prompt} />}
        </>
      )}
      {picking && (
        <TargetPicker
          menu={step.kind === "talk" ? "agents" : step.menu}
          title={step.kind === "talk" ? t("guides.step.agent_pick") : `${menu ? t(menu.label_key) : ""}: ${t("guides.step.item_pick")}`}
          onClose={() => setPicking(false)}
          onPick={(item) => {
            setPicking(false);
            set(step.kind === "talk" ? { agent_id: item.id, agent_name: item.name } : { item_id: item.id, item_name: item.name });
          }}
        />
      )}
    </Card>
  );
}
