// SPDX-License-Identifier: LicenseRef-ABPM
import { KeyRound, X } from "lucide-react";
import { useState } from "react";
import { Button, ChoiceList, PickerDialog, type PickerSource } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { Credential } from "./credentialKinds";

const CRED_SOURCE: PickerSource<Credential> = { path: "/credentials", toItem: (c) => ({ id: c.id, label: c.name }) };

/** Wybór poświadczenia: przycisk z bieżącą nazwą, wybór zawsze w oknie z szukaniem. */
export function CredentialPicker({ label, value, creds, onChange, error }: { label: string; value: string | null; creds: Credential[]; onChange: (id: string | null) => void; error?: string | null }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const current = creds.find((c) => c.id === value);
  return (
    <div className="space-y-1">
      <p className="text-sm font-medium">{label}</p>
      <div className="flex items-center gap-1">
        <Button aria-label={`${t("choice.choose")}: ${label}`} aria-invalid={error ? true : undefined} onClick={() => setOpen(true)} className={`h-auto max-w-full justify-start text-left ${error ? "border-danger" : ""}`}>
          <KeyRound size={14} aria-hidden className="shrink-0" />
          <span className="min-w-0 whitespace-normal break-words">{current ? `${current.name} · ${t(`cred.kind.${current.kind}`)}` : value ? value : t("svc.cred.none")}</span>
        </Button>
        {value && (
          <Button variant="ghost" aria-label={`${t("svc.cred.clear")}: ${label}`} onClick={() => onChange(null)}>
            <X size={14} aria-hidden />
          </Button>
        )}
      </div>
      {error && <p className="text-xs text-danger">{error}</p>}
      <PickerDialog
        open={open}
        onOpenChange={setOpen}
        title={label}
        source={CRED_SOURCE}
        render={(rows) => (
          <ChoiceList
            label={label}
            value={value ?? ""}
            choices={rows.map((c) => ({ value: c.id, label: c.name, detail: t(`cred.kind.${c.kind}`) }))}
            onChange={(id) => {
              onChange(id || null);
              setOpen(false);
            }}
          />
        )}
      />
    </div>
  );
}
