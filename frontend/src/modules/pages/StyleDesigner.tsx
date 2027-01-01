// SPDX-License-Identifier: LicenseRef-ABPM
/** Podwidok elementu „Style”: wygląd opisany słowami, agent układa style, podgląd, poprawki i cofanie. */
import { Palette, Undo2, Wand2 } from "lucide-react";
import { useEffect, useId, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { Alert, Button, Card, ChoiceField, ProgressIndicator, Segmented, Switch } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { PAGE_LOOKS, toPageLook, type PageLook } from "@/shared/pageLooks";
import { previewLook } from "./PageStyle";
import type { Component } from "./pagesApi";
import { StylePreview } from "./StylePreview";

/** Poprzedni wygląd i polecenie, które go zmieniło. */
export interface StyleStep {
  css: string;
  prompt: string;
}

const EXAMPLES = ["rounded", "header", "large"] as const;
type Theme = "light" | "dark";

/** Przełącza motyw całego ekranu na czas podglądu (kolory motywu i reguły `.dark`), po wyjściu przywraca. */
function usePreviewTheme() {
  const [theme, setTheme] = useState<Theme>(() => (document.documentElement.classList.contains("dark") ? "dark" : "light"));
  const before = useRef(document.documentElement.classList.contains("dark"));
  useEffect(() => {
    const was = before.current;
    return () => void document.documentElement.classList.toggle("dark", was);
  }, []);
  const pick = (next: Theme) => {
    document.documentElement.classList.toggle("dark", next === "dark");
    setTheme(next);
  };
  return [theme, pick] as const;
}

export function StyleDesigner({
  c,
  components,
  history,
  onHistory,
  onChange,
}: {
  c: Component;
  components: Component[];
  history: StyleStep[];
  onHistory: Dispatch<SetStateAction<StyleStep[]>>;
  onChange: (patch: Partial<Component>) => void;
}) {
  const t = useT();
  const promptId = useId();
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<{ css: string; system: PageLook } | null>(null);
  const [theme, setTheme] = usePreviewTheme();
  const css = c.css ?? "";

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      api<{ css: string; system_look?: string }>("/pages/style/preview", { method: "POST", body: { css }, signal: ctrl.signal }).then(
        (r) => setPreview({ css: r.css, system: toPageLook(r.system_look) }),
        (e: unknown) => {
          if ((e as Error).name !== "AbortError") setError(humanMessage(e));
        },
      );
    }, 250);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [css]);

  const generate = async () => {
    const wish = prompt.trim();
    if (!wish || busy) return;
    setBusy(true);
    setError(null);
    setNote("");
    try {
      const elements = components.filter((x) => x.type !== "style" && !(x.type === "section" && !x.title)).map((x) => ({ id: x.id, type: x.type, title: x.title }));
      const out = await api<{ css: string; dropped: number }>("/pages/style/generate", { method: "POST", body: { prompt: wish, css, elements } });
      onHistory((h) => [...h.slice(-19), { css, prompt: wish }]);
      onChange({ css: out.css });
      setPrompt("");
      if (out.dropped > 0) setNote(t("pages.style.dropped", { n: out.dropped }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const undo = () => {
    const last = history[history.length - 1];
    if (!last) return;
    onHistory(history.slice(0, -1));
    onChange({ css: last.css });
    setPrompt(last.prompt);
    setNote("");
  };

  return (
    <>
      <Card title={t("pages.style.look_section")} icon={Palette} collapseKey="page.style.look" info={t("pages.style.look_info")}>
        <Switch checked={!!c.system_off} onChange={(on) => onChange({ system_off: on, look: "" })} label={t("pages.style.system_off")} />
        {c.system_off ? (
          <ChoiceField label={t("pages.style.look")} value={toPageLook(c.look)} onChange={(v) => onChange({ look: toPageLook(v) })} choices={PAGE_LOOKS.map((v) => ({ value: v, label: t(`pages.look.${v}`) }))} />
        ) : (
          preview && <p className="text-sm text-muted">{t("pages.style.system_now", { name: t(`pages.look.${preview.system}`) })}</p>
        )}
      </Card>
      <Card title={t("pages.style.describe")} icon={Wand2} collapseKey="page.style.describe" info={t("pages.style.info")}>
        <div className="space-y-1">
          <label htmlFor={promptId} className="text-sm text-muted">
            {t(css ? "pages.style.prompt_more" : "pages.style.prompt")}
          </label>
          <textarea
            id={promptId}
            rows={3}
            maxLength={2000}
            value={prompt}
            placeholder={t("pages.style.placeholder")}
            onChange={(e) => setPrompt(e.target.value)}
            className="w-full min-w-0 resize-y rounded-md border border-field bg-surface px-2.5 py-1.5 text-sm text-text"
          />
        </div>
        {!css && (
          <div className="flex flex-wrap gap-1.5">
            {EXAMPLES.map((key) => (
              <button key={key} type="button" onClick={() => setPrompt(t(`pages.style.example.${key}`))} className="rounded-full border border-field px-2.5 py-1 text-left text-xs text-muted hover:border-accent hover:text-accent">
                {t(`pages.style.example.${key}`)}
              </button>
            ))}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" busy={busy} disabled={!prompt.trim()} onClick={() => void generate()}>
            <Wand2 size={14} aria-hidden />
            {t(css ? "pages.style.improve" : "pages.style.generate")}
          </Button>
          <Button variant="ghost" disabled={busy || history.length === 0} onClick={undo}>
            <Undo2 size={14} aria-hidden />
            {t("pages.style.undo")}
          </Button>
          {css && (
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => {
                onHistory((h) => [...h.slice(-19), { css, prompt: "" }]);
                onChange({ css: "" });
              }}
            >
              {t("pages.style.clear")}
            </Button>
          )}
        </div>
        <ProgressIndicator active={busy} step={t("pages.style.working")} />
        {error && <Alert>{error}</Alert>}
        {note && (
          <p role="status" className="text-sm text-warning">
            {note}
          </p>
        )}
        {history.some((h) => h.prompt) && (
          <ol aria-label={t("pages.style.history")} className="list-decimal space-y-0.5 pl-5 text-xs text-muted">
            {history.map((h, i) => (h.prompt ? <li key={i} className="break-words">{h.prompt}</li> : null))}
          </ol>
        )}
      </Card>
      <Card
        title={t("pages.style.preview")}
        collapseKey="page.style.preview"
        info={t("pages.style.preview_info")}
        actions={
          <Segmented<Theme>
            label={t("pages.style.theme")}
            value={theme}
            onChange={setTheme}
            options={[
              { value: "light", label: t("theme.light") },
              { value: "dark", label: t("theme.dark") },
            ]}
          />
        }
      >
        {preview ? <StylePreview css={preview.css} look={previewLook(c, preview.system)} components={components} /> : <ProgressIndicator active step={t("pages.loading")} />}
      </Card>
      <AdvancedOnly>
        <Card title={t("pages.style.code")} collapseKey="page.style.code">
          <textarea aria-label={t("pages.style.code")} rows={10} spellCheck={false} maxLength={20_000} value={css} onChange={(e) => onChange({ css: e.target.value })} className="w-full min-w-0 resize-y rounded-md border border-field bg-surface px-2.5 py-1.5 font-mono text-xs text-text" />
        </Card>
      </AdvancedOnly>
    </>
  );
}
