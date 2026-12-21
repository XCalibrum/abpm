// SPDX-License-Identifier: LicenseRef-ABPM
import { useState } from "react";
import { Cloud, Mail, Monitor, Smartphone, type LucideIcon } from "lucide-react";
import { Card, ChoiceField, Switch } from "@/modules/design_system";
import { allFields, formOf } from "@/modules/forms";
import { useChannelKinds } from "@/modules/settings/api";
import { useT } from "@/shared/i18n";
import { CHANNEL_KINDS, MAIL_PARTS, newChannel, type Channel, type ChannelKind, type ProcessDetail } from "./processApi";
import { ProcessForm } from "./ProcessFormPages";

const ICONS: Record<ChannelKind, LucideIcon> = { desktop: Monitor, mobile: Smartphone, mail: Mail, salesforce: Cloud };
/** parametry, do których aplikacja może wpisać tekst */
const TEXT_TYPES = new Set(["text", "textarea", "choice", "number", "date", "amount"]);

/** Wybór parametru wejściowego (albo danych wejściowych przebiegu), do którego trafia tekst z aplikacji. */
function InputChoice({ label, process, value, onChange }: { label: string; process: ProcessDetail; value: string; onChange: (key: string) => void }) {
  const t = useT();
  const fields = allFields(formOf(process.spec.inputs)).filter((f) => f.key && TEXT_TYPES.has(f.type));
  return (
    <div className="space-y-1">
      <p className="text-sm text-muted">{label}</p>
      <ChoiceField
        label={label}
        value={value}
        onChange={onChange}
        choices={[{ value: "", label: t("process.channels.to_input") }, ...fields.map((f) => ({ value: f.key, label: f.label || f.key }))]}
      />
    </div>
  );
}

function ChannelCard({ kind, process, value, onChange }: { kind: ChannelKind; process: ProcessDetail; value: Channel | null; onChange: (next: Channel | null) => void }) {
  const t = useT();
  const name = t(`process.channels.kind.${kind}`);
  return (
    <Card title={name} icon={ICONS[kind]} info={`${t(`process.channels.about.${kind}`)} ${t("process.channels.info")}`}>
      <Switch checked={value !== null} onChange={(on) => onChange(on ? newChannel(kind) : null)} label={t("process.channels.on")} ariaLabel={t("process.channels.available", { name })} />
      {value && kind !== "mail" && <InputChoice label={t("process.channels.text_to")} process={process} value={value.input_key} onChange={(input_key) => onChange({ ...value, input_key })} />}
      {value &&
        kind === "mail" &&
        MAIL_PARTS.map((part) => (
          <InputChoice key={part} label={t(`process.channels.mail.${part}`)} process={process} value={value.mail[part]} onChange={(key) => onChange({ ...value, mail: { ...value.mail, [part]: key } })} />
        ))}
      {value && <Switch checked={value.show_result} onChange={(show_result) => onChange({ ...value, show_result })} label={t("process.channels.show_result")} />}
    </Card>
  );
}

function ChannelsFields({ process, onChange }: { process: ProcessDetail; onChange: (channels: Channel[]) => void }) {
  const kinds = useChannelKinds();
  const [channels, setChannels] = useState<Channel[]>(process.spec.channels ?? []);
  const set = (kind: ChannelKind, next: Channel | null) => {
    const rest = channels.filter((c) => c.kind !== kind);
    const all = next ? [...rest, next] : rest;
    const ordered = CHANNEL_KINDS.flatMap((k) => all.filter((c) => c.kind === k));
    setChannels(ordered);
    onChange(ordered);
  };
  return (
    <>
      {CHANNEL_KINDS.filter((kind) => kinds[kind]).map((kind) => (
        <ChannelCard key={kind} kind={kind} process={process} value={channels.find((c) => c.kind === kind) ?? null} onChange={(next) => set(kind, next)} />
      ))}
    </>
  );
}

/** „Dostępny w” `/processes/:processId/channels`: aplikacje zewnętrzne, z których osoba uruchomi proces. */
export function ProcessChannelsPage() {
  const t = useT();
  const [channels, setChannels] = useState<Channel[] | null>(null);
  return (
    <ProcessForm title={t("process.channels")} build={() => (channels ? (spec) => ({ ...spec, channels }) : null)}>
      {(p) => <ChannelsFields process={p} onChange={setChannels} />}
    </ProcessForm>
  );
}
