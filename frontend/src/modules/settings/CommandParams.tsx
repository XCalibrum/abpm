// SPDX-License-Identifier: LicenseRef-ABPM
import { X } from "lucide-react";
import { useState } from "react";
import { Button, EntryActions, EntryList, InputField, Modal, onEnter, Segmented, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { CommandParam } from "./CommandsCard";

type Kind = "any" | "number" | "name" | "choices" | "pattern";

/** Gotowe reguły, żeby nie trzeba było pisać wyrażeń regularnych. */
const PRESETS = { number: "\\d+", name: "[A-Za-z0-9_-]{1,64}" };
const NAME = /^[a-z][a-z0-9_]{0,31}$/;
const EMPTY: CommandParam = { name: "", description: "", pattern: "", choices: [], required: true, default: "" };

export function kindOf(p: CommandParam): Kind {
  if (p.choices.length) return "choices";
  if (!p.pattern) return "any";
  if (p.pattern === PRESETS.number) return "number";
  return p.pattern === PRESETS.name ? "name" : "pattern";
}

function ParamEntry({ title, initial, adding, taken, onSave, onClose }: { title: string; initial: CommandParam; adding: boolean; taken: string[]; onSave: (param: CommandParam) => void; onClose: () => void }) {
  const t = useT();
  const [draft, setDraft] = useState(initial);
  const [kind, setKind] = useState<Kind>(kindOf(initial));
  const [choice, setChoice] = useState("");
  const set = <K extends keyof CommandParam>(key: K, value: CommandParam[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const choices = choice.trim() && !draft.choices.includes(choice.trim()) ? [...draft.choices, choice.trim()] : draft.choices;
  const addChoice = () => {
    set("choices", choices);
    setChoice("");
  };
  const issue = draft.name && !NAME.test(draft.name) ? t("commands.param.name_invalid") : taken.includes(draft.name) ? t("commands.param.name_taken") : undefined;
  const blocked = !draft.name || !!issue || (kind === "choices" && !choices.length) || (kind === "pattern" && !draft.pattern.trim());
  const save = () => {
    if (blocked) return;
    onSave({
      ...draft,
      pattern: kind === "number" || kind === "name" ? PRESETS[kind] : kind === "pattern" ? draft.pattern.trim() : "",
      choices: kind === "choices" ? choices : [],
    });
    onClose();
  };
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={title}>
      <div className="flex flex-col gap-3" role="presentation" onKeyDown={onEnter(save)}>
        <InputField label={t("commands.param.name")} value={draft.name} onChange={(v) => set("name", v.toLowerCase().replace(/\s/g, "_"))} error={issue} placeholder="alias" />
        <InputField label={t("commands.param.description")} value={draft.description} onChange={(v) => set("description", v)} maxLength={300} />
        <div className="flex flex-col items-start gap-1">
          <span className="text-sm text-muted">{t("commands.param.kind")}</span>
          <Segmented<Kind>
            label={t("commands.param.kind")}
            value={kind}
            onChange={setKind}
            options={(["any", "number", "name", "choices", "pattern"] as const).map((value) => ({ value, label: t(`commands.param.kind.${value}`) }))}
          />
        </div>
        {kind === "pattern" && <InputField label={t("commands.param.pattern")} value={draft.pattern} onChange={(v) => set("pattern", v)} info={t("commands.param.pattern_hint")} placeholder="[a-z]{2,10}" maxLength={200} />}
        {kind === "choices" && (
          <div className="flex flex-col gap-1.5">
            <div
              className="flex items-end gap-2"
              role="presentation"
              onKeyDown={(e) => {
                if (e.key !== "Enter" || (e.target as HTMLElement).tagName !== "INPUT") return;
                e.preventDefault();
                e.stopPropagation();
                addChoice();
              }}
            >
              <InputField label={t("commands.param.choice")} value={choice} onChange={setChoice} className="min-w-0 flex-1" />
              <Button disabled={!choice.trim()} onClick={addChoice}>
                {t("commands.param.choice_add")}
              </Button>
            </div>
            <ul aria-label={t("commands.param.kind.choices")} className="flex flex-wrap gap-1.5">
              {draft.choices.map((c) => (
                <li key={c} className="flex items-center gap-1 rounded-full border border-border bg-raised py-0.5 pl-2.5 pr-1 text-sm">
                  <span className="break-all">{c}</span>
                  <button type="button" aria-label={t("list.remove", { name: c })} onClick={() => set("choices", draft.choices.filter((x) => x !== c))} className="grid h-5 w-5 place-items-center rounded-full text-muted hover:text-danger">
                    <X size={12} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <Switch checked={draft.required} onChange={(v) => set("required", v)} label={t("commands.param.required")} />
        <InputField label={t("commands.param.default")} value={draft.default} onChange={(v) => set("default", v)} />
        <EntryActions adding={adding} disabled={blocked} onSave={save} onClose={onClose} />
      </div>
    </Modal>
  );
}

/** Parametry komendy: lista i okno z formularzem. `onChange` dostaje też zmienioną nazwę, żeby poprawić argumenty. */
export function CommandParams({ params, args, onChange }: { params: CommandParam[]; args: string[]; onChange: (next: CommandParam[], renamed?: { from: string; to: string }) => void }) {
  const t = useT();
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const current = editing === null || editing === "new" ? EMPTY : (params[editing] ?? EMPTY);
  return (
    <>
      <EntryList
        label={t("commands.params")}
        items={params}
        max={20}
        addLabel={t("commands.param.add")}
        nameOf={(p) => p.name}
        render={(p) => (
          <span className="flex flex-wrap items-baseline gap-x-3">
            <span className="font-mono text-xs font-semibold">{`{${p.name}}`}</span>
            {p.description && <span>{p.description}</span>}
            <span className="text-xs text-muted">{kindOf(p) === "choices" ? p.choices.join(", ") : t(`commands.param.kind.${kindOf(p)}`)}</span>
            {!p.required && <span className="text-xs text-muted">{t("commands.param.optional")}</span>}
            {!args.some((a) => a.includes(`{${p.name}}`)) && <span className="text-xs text-warning">{t("commands.param.unused")}</span>}
          </span>
        )}
        onChange={(next) => onChange(next)}
        onAdd={() => setEditing("new")}
        onEdit={setEditing}
      />
      {editing !== null && (
        <ParamEntry
          title={editing === "new" ? t("commands.param.add") : t("commands.param.edit")}
          initial={current}
          adding={editing === "new"}
          taken={params.filter((_, i) => i !== editing).map((p) => p.name)}
          onClose={() => setEditing(null)}
          onSave={(param) =>
            editing === "new"
              ? onChange([...params, param])
              : onChange(
                  params.map((p, i) => (i === editing ? param : p)),
                  current.name !== param.name ? { from: current.name, to: param.name } : undefined,
                )
          }
        />
      )}
    </>
  );
}
