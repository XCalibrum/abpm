// SPDX-License-Identifier: LicenseRef-ABPM
import { InputField, Segmented, TextArea } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import type { ApiIssue } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { BROWSER_ADDRESS, BROWSER_EDIT, BROWSER_MANUAL, BROWSER_OWN, KIND_FIELDS, KIND_ORDER, type CredentialKind } from "./credentialKinds";

export interface CredentialDraft {
  name: string;
  kind: CredentialKind;
  values: Record<string, string>;
}

export const emptyDraft = (kind: CredentialKind = "api_key", name = ""): CredentialDraft => ({ name, kind, values: {} });

/** Podział wartości formularza na sekret i metadane (API A06). Puste pola pomijamy. */
export function toPayload(draft: CredentialDraft): { secret: Record<string, string>; meta: Record<string, string> } {
  const secret: Record<string, string> = {};
  const meta: Record<string, string> = {};
  for (const f of KIND_FIELDS[draft.kind]) {
    const v = (draft.values[f.key] ?? "").trim();
    if (!v) continue;
    (f.secret ? secret : meta)[f.key] = f.secret ? (draft.values[f.key] ?? "") : v;
  }
  return { secret, meta };
}

function issueFor(issues: ApiIssue[], path: string): string | null {
  return issues.find((i) => i.path === path)?.message ?? null;
}

/**
 * Formularz poświadczenia: nazwa, rodzaj, pola sekretu. Używany w Poświadczeniach i w kreatorze usługi.
 * `editing` = zmiana istniejącego: rodzaj zablokowany, puste pola sekretu = bez zmian.
 */
export function CredentialForm({
  draft,
  onChange,
  issues = [],
  editing = false,
  showName = true,
  originalKind,
  browserLogin = false,
  manual = false,
  onManualChange,
  needsLogin = false,
}: {
  draft: CredentialDraft;
  onChange: (next: CredentialDraft) => void;
  issues?: ApiIssue[];
  editing?: boolean;
  showName?: boolean;
  /** rodzaj zapisanego poświadczenia: po zmianie rodzaju trzeba podać komplet danych nowego */
  originalKind?: CredentialKind;
  /** czy można wybrać logowanie w przeglądarce (tylko ekran Poświadczeń: wymaga przejścia do dostawcy) */
  browserLogin?: boolean;
  /** serwer wymaga danych klienta albo adresów wpisanych ręcznie */
  manual?: boolean;
  /** zmiana trybu na ekranie dodawania: z adresu systemu albo własna aplikacja */
  onManualChange?: (manual: boolean) => void;
  /** zapisane logowanie bez sekretu (z paczki): w formularzu są też dane klienta aplikacji */
  needsLogin?: boolean;
}) {
  const t = useT();
  const keepSecret = editing && (originalKind === undefined || originalKind === draft.kind);
  const set = (key: string, value: string) => onChange({ ...draft, values: { ...draft.values, [key]: value } });
  const browser = draft.kind === "oauth2_browser";
  const fields = !browser ? KIND_FIELDS[draft.kind] : editing ? [...BROWSER_EDIT, ...BROWSER_MANUAL.map((f) => ({ ...f, optional: !(needsLogin && f.key === "client_id") }))] : manual ? BROWSER_OWN : BROWSER_ADDRESS;
  // zapisanego logowania nie zamienia się w inny rodzaj ani odwrotnie
  const kinds = KIND_ORDER.filter((k) => k !== "oauth2_browser" || (browserLogin && !editing));
  const field = (f: (typeof fields)[number]) =>
    f.choices ? (
      <div key={`${draft.kind}-${f.key}`} className="flex flex-col gap-1">
        <span className="text-sm text-muted">{t(f.labelKey)}</span>
        <Segmented<string>
          label={t(f.labelKey)}
          value={draft.values[f.key] || f.choices[0]!}
          onChange={(v) => set(f.key, v)}
          options={f.choices.map((c) => ({ value: c, label: t(`cred.choice.${c}`) }))}
        />
      </div>
    ) : f.type === "pem" ? (
      <div key={`${draft.kind}-${f.key}`} className="flex flex-col gap-1">
        <TextArea
          label={t(f.labelKey)}
          value={draft.values[f.key] ?? ""}
          onChange={(v) => set(f.key, v)}
          rows={5}
          mono
          placeholder={keepSecret ? t("cred.unchanged") : "-----BEGIN PRIVATE KEY-----"}
          error={issueFor(issues, `secret.${f.key}`)}
        />
      </div>
    ) : (
    <InputField
      key={`${draft.kind}-${f.key}`}
      label={t(f.labelKey)}
      type={f.type ?? "text"}
      value={draft.values[f.key] ?? ""}
      onChange={(v) => set(f.key, v)}
      placeholder={keepSecret && f.secret ? t("cred.unchanged") : f.key === "scope" ? "read write" : f.key === "name" ? "X-API-Key" : undefined}
      required={!keepSecret && !f.advanced && !f.optional}
      error={issueFor(issues, `${f.secret ? "secret" : "meta"}.${f.key}`)}
    />
    );
  return (
    <div className="space-y-3">
      {showName && (
        <InputField label={t("cred.name")} value={draft.name} onChange={(name) => onChange({ ...draft, name })} required error={issueFor(issues, "name")} />
      )}
      {editing && browser && (
        <div className="flex flex-col gap-1">
          <span className="text-sm text-muted">{t("cred.kind")}</span>
          <span className="text-sm">{t("cred.kind.oauth2_browser")}</span>
        </div>
      )}
      {!(editing && browser) && (
      <div className="flex flex-col gap-1">
        <span className="text-sm text-muted">{t("cred.kind")}</span>
        <Segmented<CredentialKind>
          label={t("cred.kind")}
          value={draft.kind}
          onChange={(kind) => onChange({ ...draft, kind, values: {} })}
          options={kinds.map((k) => ({ value: k, label: t(`cred.kind.${k}`) }))}
        />
        {editing && !keepSecret && <span className="text-xs text-muted">{t("cred.kind_change_hint")}</span>}
      </div>
      )}
      {browser && !editing && onManualChange && (
        <div className="flex flex-col gap-1">
          <span className="text-sm text-muted">{t("cred.oauth.mode")}</span>
          <Segmented<"auto" | "own">
            label={t("cred.oauth.mode")}
            value={manual ? "own" : "auto"}
            onChange={(v) => onManualChange(v === "own")}
            options={[
              { value: "auto", label: t("cred.oauth.mode.auto") },
              { value: "own", label: t("cred.oauth.mode.own") },
            ]}
          />
        </div>
      )}
      {browser && !editing && manual && <p className="text-xs text-muted">{t("cred.oauth.callback_hint", { url: `${window.location.origin}/api/credentials/oauth/callback` })}</p>}
      {fields.filter((f) => !f.advanced).map(field)}
      {fields.some((f) => f.advanced) && <AdvancedOnly>{fields.filter((f) => f.advanced).map(field)}</AdvancedOnly>}
    </div>
  );
}
