// SPDX-License-Identifier: LicenseRef-ABPM
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { Button, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { FormField } from "./formModel";

/** Rodzaje pól z opisem dla AI: tylko te z zawartością do ułożenia. Proste pola (tekst, liczba, data, tak/nie) ustawia się wprost. */
export const AI_FIELD_TYPES: FormField["type"][] = ["choice", "multi", "info", "table"];

/** Zmiany, które „Zastosuj” nakłada na pole: wszystko poza kluczem (klucz jest stały po dodaniu pola). */
export function patchFromProposal(proposal: FormField, current: FormField): Partial<FormField> {
  const { key: _key, ...rest } = proposal;
  void _key;
  return { ...rest, type: current.type, ai: current.ai, prompt: current.prompt };
}

/** Krótki opis propozycji do podglądu przed zatwierdzeniem. */
function describe(f: FormField, t: (k: string, p?: Record<string, string | number>) => string): string[] {
  const out = [`${t("form.ai.label")}: ${f.label || "—"}`];
  if (f.type === "table") {
    out.push(`${t("form.ai.columns")}: ${(f.columns ?? []).map((c) => `${c.label} (${c.format ?? "text"}, ${c.align ?? "left"})`).join(", ") || "—"}`);
    if ((f.rows ?? []).length) out.push(t("form.ai.rows", { n: f.rows!.length }));
  }
  if (f.options?.length) out.push(`${t("form.ai.options")}: ${f.options.map((o) => o.label).join(", ")}`);
  if (f.type === "info" && f.value) out.push(f.value.slice(0, 160));
  if (f.help) out.push(`${t("form.ai.help")}: ${f.help}`);
  return out;
}

/**
 * Tryb „opisz słowami” (przełącznik „Techniczny” wyłączony): użytkownik pisze, jak ma wyglądać element, AI proponuje pole,
 * a człowiek zatwierdza „Zastosuj” albo poprawia opis. AI nigdy nie zapisuje pola bez zatwierdzenia.
 */
export function AiFieldAssistant({ field, onApply, onDescribe }: { field: FormField; onApply: (patch: Partial<FormField>) => void; /** czy jest opis „jak ma wyglądać” (wtedy bez stałej wartości) */ onDescribe?: (on: boolean) => void }) {
  const t = useT();
  const [description, setDescription] = useState("");
  const [proposal, setProposal] = useState<FormField | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const ask = async () => {
    setBusy(true);
    setError(null);
    setProposal(null);
    try {
      const r = await api<{ field: FormField }>("/forms/suggest-field", { method: "POST", body: { type: field.type, description, label: field.label } });
      setProposal(r.field);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2 rounded-lg border border-accent/40 bg-accent/5 p-3">
      <TextArea label={t("form.ai.describe")} value={description} onChange={(v) => { setDescription(v); onDescribe?.(v.trim().length > 0); }} rows={3} placeholder={t("form.ai.placeholder")} />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" disabled={description.trim().length < 3} busy={busy} onClick={() => void ask()}>
          <Sparkles size={14} aria-hidden />
          {t("form.ai.suggest")}
        </Button>
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </div>
      {proposal && (
        <div role="group" aria-label={t("form.ai.proposal")} className="space-y-2 rounded-md border border-border bg-surface p-3 text-sm">
          <p className="font-medium">{t("form.ai.proposal")}</p>
          <ul className="space-y-0.5 text-xs">
            {describe(proposal, t).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          <div className="flex gap-2">
            <Button
              variant="primary"
              onClick={() => {
                onApply(patchFromProposal(proposal, field));
                setProposal(null);
                setDescription("");
              }}
            >
              {t("form.ai.apply")}
            </Button>
            <Button variant="ghost" onClick={() => setProposal(null)}>
              {t("form.ai.discard")}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
