// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { InputField, Segmented } from "@/modules/design_system";
import { CredentialPicker } from "@/modules/services/CredentialPicker";
import type { Credential } from "@/modules/services/credentialKinds";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** Opcje webhooka, których wymagają dostawcy zdarzeń. Puste pole = opcja wyłączona. */
export interface WebhookConfig {
  verify?: { challenge_param?: string; token_param?: string; token?: string };
  signature?: { header?: string; prefix?: string; algorithm?: string; encoding?: string; credential_id?: string; timestamp_header?: string; timestamp_format?: string };
  response_status?: number;
  split?: string;
  dedupe?: string;
}

export interface WebhookState {
  challenge_param: string;
  token_param: string;
  token: string;
  header: string;
  prefix: string;
  algorithm: string;
  encoding: string;
  credential_id: string;
  timestamp_header: string;
  timestamp_format: string;
  status: string;
  split: string;
  dedupe: string;
}

export function webhookState(cfg: WebhookConfig = {}): WebhookState {
  return {
    challenge_param: cfg.verify?.challenge_param ?? "",
    token_param: cfg.verify?.token_param ?? "",
    token: cfg.verify?.token ?? "",
    header: cfg.signature?.header ?? "",
    prefix: cfg.signature?.prefix ?? "",
    algorithm: cfg.signature?.algorithm ?? "sha256",
    encoding: cfg.signature?.encoding ?? "hex",
    credential_id: cfg.signature?.credential_id ?? "",
    timestamp_header: cfg.signature?.timestamp_header ?? "",
    timestamp_format: cfg.signature?.timestamp_format ?? "dot",
    status: String(cfg.response_status ?? 202),
    split: cfg.split ?? "",
    dedupe: cfg.dedupe ?? "",
  };
}

/** Do zapisu idą tylko włączone opcje. */
export function webhookConfig(s: WebhookState): WebhookConfig {
  const verify = { challenge_param: s.challenge_param.trim(), token_param: s.token_param.trim(), token: s.token.trim() };
  const signature = { header: s.header.trim(), prefix: s.prefix.trim(), algorithm: s.algorithm, encoding: s.encoding, credential_id: s.credential_id, ...(s.timestamp_header.trim() ? { timestamp_header: s.timestamp_header.trim(), timestamp_format: s.timestamp_format } : {}) };
  return {
    ...(verify.challenge_param || verify.token_param || verify.token ? { verify } : {}),
    ...(signature.header || signature.credential_id ? { signature } : {}),
    ...(s.status !== "202" ? { response_status: Number(s.status) } : {}),
    ...(s.split.trim() ? { split: s.split.trim() } : {}),
    ...(s.dedupe.trim() ? { dedupe: s.dedupe.trim() } : {}),
  };
}

const CREDENTIAL_KINDS = ["api_key", "bearer"];

export function WebhookOptions({ value, onChange, error }: { value: WebhookState; onChange: (v: WebhookState) => void; error?: string }) {
  const t = useT();
  const [creds, setCreds] = useState<Credential[]>([]);
  useEffect(() => {
    api<{ items: Credential[] }>("/credentials?limit=100").then(
      (r) => setCreds(r.items.filter((c) => CREDENTIAL_KINDS.includes(c.kind))),
      () => setCreds([]),
    );
  }, []);
  const set = (patch: Partial<WebhookState>) => onChange({ ...value, ...patch });
  const used = Object.keys(webhookConfig(value)).length > 0;
  // Pola, które działają tylko razem: gdy wypełniono jedno, drugie staje się wymagane i dostaje podpowiedź.
  const hasHeader = value.header.trim() !== "";
  const hasSecret = value.credential_id !== "";
  const hasTokenParam = value.token_param.trim() !== "";
  const hasToken = value.token.trim() !== "";
  const missingHeader = hasSecret && !hasHeader ? t("trigger.webhook.pair_missing") : undefined;
  const missingSecret = hasHeader && !hasSecret ? t("trigger.webhook.pair_missing") : undefined;
  const missingTokenParam = hasToken && !hasTokenParam ? t("trigger.webhook.pair_missing") : undefined;
  const missingToken = hasTokenParam && !hasToken ? t("trigger.webhook.pair_missing") : undefined;
  const [open, setOpen] = useState(false);
  // Pola z "challenge_param" i "prefix" nie włączają sekcji same, więc o jej stanie decyduje zaznaczenie.
  const [verifyOn, setVerifyOn] = useState(() => hasTokenParam || hasToken || value.challenge_param.trim() !== "");
  const [signatureOn, setSignatureOn] = useState(() => hasHeader || hasSecret);
  // Usługa często wczytuje się po pierwszym renderze, więc zaznaczenie musi nadążyć za wczytanymi wartościami.
  const filledVerify = hasTokenParam || hasToken || value.challenge_param.trim() !== "";
  useEffect(() => {
    if (filledVerify) setVerifyOn(true);
  }, [filledVerify]);
  useEffect(() => {
    if (hasHeader || hasSecret) setSignatureOn(true);
  }, [hasHeader, hasSecret]);
  const toggleVerify =(on: boolean) => {
    setVerifyOn(on);
    if (!on) set({ challenge_param: "", token_param: "", token: "" });
  };
  const toggleSignature = (on: boolean) => {
    setSignatureOn(on);
    if (!on) set({ header: "", prefix: "", algorithm: "sha256", encoding: "hex", credential_id: "", timestamp_header: "", timestamp_format: "dot" });
  };
  return (
    <details className="rounded-md border border-border" open={open || used} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="cursor-pointer select-none px-3 py-2 text-sm text-muted">{t("trigger.webhook.options")}</summary>
      <div className="space-y-4 p-3">
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">
            <label className="flex items-center gap-2">
              <input type="checkbox" className="h-4 w-4 shrink-0" checked={verifyOn} onChange={(e) => toggleVerify(e.target.checked)} />
              {t("trigger.webhook.verify")}
            </label>
          </legend>
          {verifyOn && (
            <>
              <p className="text-xs text-muted">{t("trigger.webhook.verify_hint")}</p>
              <div className="grid gap-3 sm:grid-cols-3">
                <InputField label={t("trigger.webhook.challenge_param")} value={value.challenge_param} onChange={(v) => set({ challenge_param: v })} placeholder="hub.challenge" />
                <InputField label={t("trigger.webhook.token_param")} value={value.token_param} onChange={(v) => set({ token_param: v })} placeholder="hub.verify_token" required={hasToken} error={missingTokenParam} />
                <InputField label={t("trigger.webhook.token")} value={value.token} onChange={(v) => set({ token: v })} required={hasTokenParam} error={missingToken} />
              </div>
            </>
          )}
        </fieldset>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">
            <label className="flex items-center gap-2">
              <input type="checkbox" className="h-4 w-4 shrink-0" checked={signatureOn} onChange={(e) => toggleSignature(e.target.checked)} />
              {t("trigger.webhook.signature")}
            </label>
          </legend>
          {signatureOn && (
            <>
              <p className="text-xs text-muted">{t("trigger.webhook.signature_hint")}</p>
              <div className="grid gap-3 sm:grid-cols-2">
                <InputField label={t("trigger.webhook.header")} value={value.header} onChange={(v) => set({ header: v })} placeholder="X-Hub-Signature-256" required={hasSecret} error={missingHeader} />
                <InputField label={t("trigger.webhook.prefix")} value={value.prefix} onChange={(v) => set({ prefix: v })} placeholder="sha256=" />
              </div>
              <div className="flex flex-wrap gap-3">
                <Segmented<string> label={t("trigger.webhook.algorithm")} value={value.algorithm} onChange={(v) => set({ algorithm: v })} options={[{ value: "sha256", label: "SHA-256" }, { value: "sha1", label: "SHA-1" }, { value: "sha512", label: "SHA-512" }]} />
                <Segmented<string> label={t("trigger.webhook.encoding")} value={value.encoding} onChange={(v) => set({ encoding: v })} options={[{ value: "hex", label: "hex" }, { value: "base64", label: "base64" }]} />
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <InputField label={t("trigger.webhook.timestamp_header")} value={value.timestamp_header} onChange={(v) => set({ timestamp_header: v })} placeholder="X-Slack-Request-Timestamp" />
                {value.timestamp_header.trim() && <p className="w-full text-xs text-muted">{t("trigger.webhook.timestamp_hint")}</p>}
                {value.timestamp_header.trim() && <Segmented<string> label={t("trigger.webhook.timestamp_format")} value={value.timestamp_format} onChange={(v) => set({ timestamp_format: v })} options={[{ value: "dot", label: "{czas}.{treść}" }, { value: "slack", label: "v0:{czas}:{treść}" }]} />}
              </div>
              <CredentialPicker label={t("trigger.webhook.secret")} value={value.credential_id || null} creds={creds} onChange={(id) => set({ credential_id: id ?? "" })} error={error ?? missingSecret} />
            </>
          )}
        </fieldset>
        <Segmented<string> label={t("trigger.webhook.status")} value={value.status} onChange={(v) => set({ status: v })} options={["200", "202", "204"].map((v) => ({ value: v, label: v }))} />
        <div className="grid gap-3 sm:grid-cols-2">
          <InputField label={t("trigger.webhook.split")} value={value.split} onChange={(v) => set({ split: v })} placeholder="entry.changes" />
          <InputField label={t("trigger.webhook.dedupe")} value={value.dedupe} onChange={(v) => set({ dedupe: v })} placeholder="value.leadgen_id" />
        </div>
      </div>
    </details>
  );
}
