// SPDX-License-Identifier: LicenseRef-ABPM
import * as Dialog from "@radix-ui/react-dialog";
import { Hourglass, Languages, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { humanMessage } from "@/shared/api";
import { fieldValues, saveFieldValue, translateField } from "@/shared/fieldTranslations";
import { useLanguages, useLocale, useT } from "@/shared/i18n";
import { cn } from "@/shared/cn";
import { Button } from "./Button";
import { ModalLayer } from "./modalLayer";

/**
 * Ikona obok pola (jak asystent AI): okno do wpisania wartości w innym języku niż ten, w którym patrzy użytkownik.
 * `fieldRef` wskazuje pole (np. `agent:<id>:name`), `value` to oryginał, z którego liczy się tłumaczenie na żądanie.
 */
export function FieldTranslations({ fieldRef, label, value, format = "plain", original }: { fieldRef: string; label: string; value: string; format?: "plain" | "markdown"; /** język, w którym jest `value`, gdy to nie język interfejsu */ original?: string }) {
  const t = useT();
  const locale = useLocale();
  const languages = useLanguages().filter((l) => l.code !== (original ?? locale));
  const [open, setOpen] = useState(false);
  const [lang, setLang] = useState("");
  const [saved, setSaved] = useState<Record<string, string>>({});
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    fieldValues(fieldRef).then(setSaved, (e) => setError(humanMessage(e)));
  }, [open, fieldRef]);
  const current = languages.some((l) => l.code === lang) ? lang : (languages[0]?.code ?? "");
  useEffect(() => setDraft(saved[current] ?? ""), [saved, current]);

  const run = async (job: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await job();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const save = (text: string) =>
    run(async () => {
      await saveFieldValue(fieldRef, current, text);
      setSaved((s) => {
        const next = { ...s };
        if (text.trim()) next[current] = text;
        else delete next[current];
        return next;
      });
    });
  const translate = () =>
    run(async () => {
      if (!value.trim()) throw new Error(t("fieldlang.empty_source"));
      setDraft(await translateField(value, current, format));
    });

  const name = t("fieldlang.open", { name: label });
  return (
    <>
      <button type="button" aria-label={name} title={name} onClick={() => setOpen(true)} className="relative z-10 grid h-6 w-6 shrink-0 place-items-center rounded-md text-muted hover:bg-accent/10 hover:text-accent">
        <Languages size={14} aria-hidden />
      </button>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <ModalLayer>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40 animate-fade-in motion-reduce:animate-none" />
            <Dialog.Content aria-describedby={undefined} className="fixed left-1/2 top-[14vh] z-50 w-[min(34rem,92vw)] -translate-x-1/2 rounded-xl border border-border bg-surface p-4 shadow-glow animate-fade-in motion-reduce:animate-none">
              <Dialog.Title className="mb-3 flex items-center gap-2 text-sm font-semibold">
                <Languages size={14} aria-hidden className="text-accent" />
                {t("fieldlang.title", { name: label })}
              </Dialog.Title>
              {languages.length === 0 ? (
                <p className="text-sm text-muted">{t("fieldlang.none")}</p>
              ) : (
                <div className="space-y-3">
                  <div role="radiogroup" aria-label={t("fieldlang.language")} className="flex flex-wrap gap-1.5">
                    {languages.map((l) => (
                      <button
                        key={l.code}
                        type="button"
                        role="radio"
                        aria-checked={l.code === current}
                        onClick={() => setLang(l.code)}
                        className={cn("rounded-md border px-2.5 py-1 text-sm", l.code === current ? "border-accent bg-accent/10 text-text" : "border-border text-muted hover:text-text")}
                      >
                        {l.name}
                        {saved[l.code] && <span className="sr-only"> ({t("fieldlang.filled")})</span>}
                        {saved[l.code] && <span aria-hidden className="ml-1 text-accent">•</span>}
                      </button>
                    ))}
                  </div>
                  <textarea
                    aria-label={t("fieldlang.value")}
                    value={draft}
                    rows={format === "markdown" ? 6 : 3}
                    disabled={busy}
                    onChange={(e) => setDraft(e.target.value)}
                    className="w-full resize-y rounded-md border border-field bg-surface px-3 py-2 text-sm"
                  />
                  <p className="text-xs text-muted">{t("fieldlang.hint")}</p>
                  {error && <p role="alert" className="text-xs text-danger">{error}</p>}
                  <div className="flex flex-wrap items-center gap-2">
                    <Button onClick={() => void save(draft)} disabled={busy}>{t("fieldlang.save")}</Button>
                    <Button onClick={() => void translate()} disabled={busy}>
                      {busy ? <Hourglass size={14} aria-hidden className="animate-pulse" /> : <Sparkles size={14} aria-hidden />}
                      {busy ? t("fieldlang.translating") : t("fieldlang.translate")}
                    </Button>
                    {saved[current] && <Button onClick={() => void save("")} disabled={busy}>{t("fieldlang.clear")}</Button>}
                  </div>
                </div>
              )}
            </Dialog.Content>
          </ModalLayer>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
