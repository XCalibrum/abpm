// SPDX-License-Identifier: LicenseRef-ABPM
import { Eye, FileText, Palette, RotateCcw, Send } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Alert, Button, Card, ChoiceField, FieldTranslations, InputField, ProgressIndicator, RichTextField, Segmented, Switch, TextField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useLanguages, useLocale, useT } from "@/shared/i18n";
import { MailImage } from "./MailImage";

type Key = "password" | "guest_code";
interface Texts {
  subject?: string;
  body?: string;
}
export interface MailDesignData {
  design: { logo_id: string; header_id: string; color: string; footer: string; agent_frame: boolean; templates: Partial<Record<Key, Texts>> };
  default_color: string;
  company_logo_id: string;
  main_language: string;
  templates: { key: Key; variables: string[]; required: string[]; defaults: Record<string, Required<Texts>> }[];
}

/** Angielskie odpowiedniki nazw wstawek, serwer rozumie obie wersje. */
const ENGLISH: Record<string, string> = { nazwa: "name", kod: "code", usługa: "service", "ważny do": "valid until" };

type Save = (body: Record<string, unknown>) => Promise<void>;

function Appearance({ data, save }: { data: MailDesignData; save: Save }) {
  const t = useT();
  const { design, main_language: main } = data;
  const [color, setColor] = useState(design.color);
  useEffect(() => setColor(design.color), [design.color]);
  return (
    <Card title={t("maildesign.look")} icon={Palette} collapseKey="mail-design">
      <MailImage label={t("maildesign.logo")} shown={design.logo_id || data.company_logo_id} empty={t("maildesign.logo.none")} removeLabel={design.logo_id ? t("maildesign.logo.company") : ""} maxSide={400} type="image/png" onSave={(logo_id) => save({ logo_id })} />
      <MailImage label={t("maildesign.header")} shown={design.header_id} empty={t("maildesign.header.none")} removeLabel={design.header_id ? t("maildesign.header.remove") : ""} maxSide={1200} type="image/jpeg" onSave={(header_id) => save({ header_id })} />
      <div className="flex flex-wrap items-end gap-2">
        <input type="color" aria-label={t("maildesign.color.pick")} value={color} onChange={(e) => setColor(e.target.value)} onBlur={() => color !== design.color && void save({ color })} className="h-9 w-12 shrink-0 cursor-pointer rounded border border-field bg-surface" />
        <TextField label={t("maildesign.color")} value={design.color} onCommit={(v) => void save({ color: v.trim() })} />
      </div>
      <RichTextField minRows={3} label={t("maildesign.footer")} value={design.footer} onCommit={(v) => void save({ footer: v.trim() })} tools={<FieldTranslations fieldRef="mail:footer" label={t("maildesign.footer")} value={design.footer} format="markdown" original={main} />} />
      <Switch label={t("maildesign.agent_frame")} checked={design.agent_frame} onChange={(agent_frame) => void save({ agent_frame })} />
    </Card>
  );
}

function Templates({ data, template, onTemplate, save, onTranslated }: { data: MailDesignData; template: Key; onTemplate: (k: Key) => void; save: Save; onTranslated: () => void }) {
  const t = useT();
  const locale = useLocale();
  const main = data.main_language;
  const info = data.templates.find((x) => x.key === template) ?? data.templates[0];
  const builtin = info?.defaults[main] ?? info?.defaults.en;
  const own = data.design.templates[template] ?? {};
  // po „Przywróć” pola powstają od nowa: odrzucony przez serwer szkic nie może w nich zostać
  const [resets, setResets] = useState(0);
  const subject = own.subject || builtin?.subject || "";
  const body = own.body || builtin?.body || "";
  // tekst równy gotowemu nie jest własnym: po aktualizacji XBPM dostanie nowszy
  const commit = (field: "subject" | "body", value: string) => void save({ templates: { [template]: { [field]: value === builtin?.[field] ? "" : value } } });
  const translations = (field: "subject" | "body", label: string, value: string) => (
    // okno tłumaczeń zapisuje samo, więc po wyjściu z niego odświeżamy podgląd
    <span onBlur={onTranslated}>
      <FieldTranslations key={`${template}:${field}`} fieldRef={`mail:${template}:${field}`} label={label} value={value} format={field === "body" ? "markdown" : "plain"} original={main} />
    </span>
  );
  return (
    <Card title={t("maildesign.templates")} icon={FileText} info={t("maildesign.templates.info")} collapseKey="mail-templates">
      <Segmented<Key> label={t("maildesign.template")} value={template} onChange={onTemplate} options={data.templates.map((x) => ({ value: x.key, label: t(`maildesign.template.${x.key}`) }))} />
      <div className="flex items-end gap-1">
        <TextField key={`${template}:${resets}`} className="min-w-0 flex-1" label={t("maildesign.subject")} value={subject} onCommit={(v) => commit("subject", v.trim())} />
        {translations("subject", t("maildesign.subject"), subject)}
      </div>
      <RichTextField
        key={`${template}:${resets}`}
        minRows={8}
        label={t("maildesign.body")}
        value={body}
        onCommit={(v) => commit("body", v.trim())}
        inserts={(info?.variables ?? []).map((name) => `{${locale === "pl" ? name : (ENGLISH[name] ?? name)}}`)}
        tools={translations("body", t("maildesign.body"), body)}
      />
      {(own.subject || own.body) && (
        <Button variant="ghost" onClick={() => void save({ templates: { [template]: { subject: "", body: "" } } }).then(() => setResets((n) => n + 1))}>
          <RotateCcw size={14} aria-hidden /> {t("maildesign.reset")}
        </Button>
      )}
    </Card>
  );
}

/** Podgląd tego, co wyjdzie: liczy go serwer, ramka nie uruchamia skryptów. */
function Preview({ template, main, revision }: { template: Key; main: string; revision: number }) {
  const t = useT();
  const languages = useLanguages();
  const [language, setLanguage] = useState("");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [width, setWidth] = useState<"wide" | "phone">("wide");
  const [shown, setShown] = useState<{ subject: string; html: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [height, setHeight] = useState(480);
  const [to, setTo] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const locale = language || main;

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    api<{ subject: string; html: string }>("/auth/mail/design/preview", { method: "POST", body: { template, locale, theme }, signal: ctrl.signal }).then(
      (r) => {
        setShown(r);
        setError(null);
        setLoading(false);
      },
      (e: unknown) => {
        if ((e as Error).name === "AbortError") return;
        setError(humanMessage(e));
        setLoading(false);
      },
    );
    return () => ctrl.abort();
  }, [template, locale, theme, revision]);

  const test = async (event: FormEvent) => {
    event.preventDefault();
    setSending(true);
    setSent(false);
    setError(null);
    try {
      await api("/auth/mail/design/test", { method: "POST", body: { template, locale, to: to.trim() } });
      setSent(true);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setSending(false);
    }
  };

  return (
    <Card title={t("maildesign.preview")} icon={Eye} collapseKey="mail-preview">
      <div className="flex flex-wrap items-center gap-3">
        <ChoiceField modal label={t("maildesign.preview.language")} value={locale} onChange={setLanguage} choices={languages.map((l) => ({ value: l.code, label: l.name }))} />
        <Segmented<"light" | "dark"> label={t("maildesign.preview.theme")} value={theme} onChange={setTheme} options={(["light", "dark"] as const).map((v) => ({ value: v, label: t(`theme.${v}`) }))} />
        <Segmented<"wide" | "phone"> label={t("maildesign.preview.width")} value={width} onChange={setWidth} options={(["wide", "phone"] as const).map((v) => ({ value: v, label: t(`maildesign.preview.${v}`) }))} />
      </div>
      {error && <Alert>{error}</Alert>}
      <ProgressIndicator active={loading} step={t("maildesign.preview.loading")} />
      {shown && (
        <div className="flex flex-col gap-2">
          <p className="break-words text-sm font-medium" data-testid="mail-subject">
            {shown.subject}
          </p>
          <iframe
            title={t("maildesign.preview.frame")}
            // bez skryptów; ten sam origin tylko po to, żeby zmierzyć wysokość
            sandbox="allow-same-origin"
            srcDoc={shown.html}
            onLoad={(e) => setHeight(Math.max(240, e.currentTarget.contentDocument?.body.scrollHeight ?? 480))}
            style={{ height, width: width === "phone" ? 420 : "100%" }}
            className="max-w-full rounded-md border border-border"
          />
        </div>
      )}
      <form onSubmit={(e) => void test(e)} noValidate className="flex flex-wrap items-end gap-3">
        <InputField label={t("maildesign.test_to")} value={to} onChange={setTo} className="min-w-0 flex-1" />
        <Button type="submit" busy={sending} disabled={!to.trim()}>
          <Send size={14} aria-hidden />
          {t("maildesign.test")}
        </Button>
      </form>
      <ProgressIndicator active={sending} />
      {sent && (
        <p role="status" className="text-sm text-success">
          {t("maildesign.tested")}
        </p>
      )}
    </Card>
  );
}

/** Wygląd wiadomości systemowych, ich teksty i podgląd. Pola zapisują się po wyjściu z pola. */
export function MailDesignCards() {
  const t = useT();
  const [data, setData] = useState<MailDesignData | null>(null);
  const [template, setTemplate] = useState<Key>("password");
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<MailDesignData>("/auth/mail/design").then(setData, (e: unknown) => setError(humanMessage(e)));
  }, []);

  const save: Save = async (body) => {
    setError(null);
    try {
      setData(await api<MailDesignData>("/auth/mail/design", { method: "PUT", body }));
      setRevision((n) => n + 1);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  if (!data?.design) return error ? <Alert>{error}</Alert> : <ProgressIndicator active step={t("maildesign.loading")} />;
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <Appearance data={data} save={save} />
      <Templates data={data} template={template} onTemplate={setTemplate} save={save} onTranslated={() => setRevision((n) => n + 1)} />
      <Preview template={template} main={data.main_language} revision={revision} />
    </>
  );
}
