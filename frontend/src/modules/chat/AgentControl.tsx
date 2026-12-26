// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot, ChevronDown } from "lucide-react";
import { useMemo, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import { Button } from "@/modules/design_system";
import { ChoiceList } from "@/modules/design_system/ChoiceList";
import { PickerDialog, type PickerSource } from "@/modules/design_system/PickerField";
import { useT } from "@/shared/i18n";
import type { Assistant } from "./AssistantPanel";

/** Przyciski w wskazanym miejscu (np. w nagłówku karty), a bez niego tam, gdzie stoją. */
export function InSlot({ slot, children }: { slot?: HTMLElement | null; children: ReactNode }) {
  if (slot === undefined) return <>{children}</>;
  return slot ? createPortal(children, slot) : null;
}

/** Okno wyboru agenta do pomocy (szukanie i strony), `path` to lista agentów, których wolno tu wybrać. */
export function AgentPickerDialog({ path, value, onPick, onClose }: { path: string; value: string | null; onPick: (agent: Assistant) => void; onClose: () => void }) {
  const t = useT();
  const source = useMemo<PickerSource<Assistant>>(() => ({ path, toItem: (a) => ({ id: a.agent_id, label: a.name }) }), [path]);
  return (
    <PickerDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={t("assistant.pick")}
      source={source}
      render={(rows) => (
        <ChoiceList
          label={t("assistant.pick")}
          value={value ?? ""}
          choices={rows.map((a) => ({ value: a.agent_id, label: a.name }))}
          onChange={(id) => {
            const next = rows.find((a) => a.agent_id === id);
            if (next) onPick(next);
            onClose();
          }}
        />
      )}
    />
  );
}

/**
 * Ikona agenta do pomocy: awatar wybranego (klik otwiera rozmowę) i strzałka zmiany agenta.
 * Bez wybranego jedna ikona, która otwiera okno wyboru.
 */
export function AgentControl({ agent, label, open, disabled, canPick, onToggle, onPick }: { agent: Assistant | null; /** dostępna nazwa przycisku rozmowy */ label: string; open: boolean; disabled?: boolean; canPick: boolean; onToggle: () => void; onPick: () => void }) {
  const t = useT();
  const pick = t("assistant.pick");
  if (!agent)
    return (
      <Button variant="ghost" disabled={disabled} aria-label={pick} title={pick} onClick={onPick}>
        <Bot size={16} aria-hidden />
      </Button>
    );
  return (
    <span className="inline-flex items-center">
      <Button variant="ghost" disabled={disabled} aria-expanded={open} aria-label={label} title={label} onClick={onToggle}>
        <AgentAvatar id={agent.agent_id} name={agent.name} color={agent.color} size={20} />
      </Button>
      {canPick && (
        <Button variant="ghost" className="px-0.5" disabled={disabled} aria-label={t("assistant.pick")} title={t("assistant.pick")} onClick={onPick}>
          <ChevronDown size={14} aria-hidden />
        </Button>
      )}
    </span>
  );
}
