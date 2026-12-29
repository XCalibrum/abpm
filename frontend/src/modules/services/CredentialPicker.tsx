// SPDX-License-Identifier: LicenseRef-ABPM
import { KeyRound, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, ChoiceList, PickerDialog, type PickerSource } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { Credential } from "./credentialKinds";

const toItem = (c: Credential) => ({ id: c.id, label: c.name });

/** Wskazane poświadczenie (lista z jednym albo pusta), żeby pokazać jego nazwę i rodzaj. */
export function useSelectedCredential(id: string): Credential[] {
  const [found, setFound] = useState<Credential[]>([]);
  useEffect(() => {
    if (!id) return;
    api<Credential>(`/credentials/${id}`).then(
      (c) => setFound([c]),
      () => setFound([]),
    );
  }, [id]);
  return found;
}

/** Wybór poświadczenia: przycisk z bieżącą nazwą, wybór zawsze w oknie z szukaniem. */
export function CredentialPicker({ label, value, creds = [], kinds, onChange, error }: { label: string; value: string | null; /** znane poświadczenia (do nazwy bieżącego) */ creds?: Credential[]; /** tylko te rodzaje do wyboru */ kinds?: readonly string[]; onChange: (id: string | null, picked?: Credential) => void; error?: string | null }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState<Credential | null>(null);
  const current = creds.find((c) => c.id === value) ?? (picked?.id === value ? picked : undefined);
  const source: PickerSource<Credential> = { path: kinds ? `/credentials?kind=${kinds.join(",")}` : "/credentials", toItem };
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
        source={source}
        render={(rows) => (
          <ChoiceList
            label={label}
            value={value ?? ""}
            choices={rows.map((c) => ({ value: c.id, label: c.name, detail: t(`cred.kind.${c.kind}`) }))}
            onChange={(id) => {
              const found = rows.find((c) => c.id === id);
              setPicked(found ?? null);
              onChange(id || null, found);
              setOpen(false);
            }}
          />
        )}
      />
    </div>
  );
}
