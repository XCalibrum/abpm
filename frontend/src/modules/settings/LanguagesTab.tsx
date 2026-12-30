// SPDX-License-Identifier: LicenseRef-ABPM
import { Languages, PenLine, Plus, Trash2, Type } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, ChoiceField, ConfirmDialog, FormPage, InputField, Pagination, Segmented, Switch, TextField } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { DICTIONARIES, getOverrides, useLanguages, useT, type Language } from "@/shared/i18n";
import { addLanguage, removeLanguage, resetText, saveText, setMainLanguages } from "@/shared/translations";
import { COMMON_LANGUAGES } from "./commonLanguages";
import { byArea, TEXT_AREAS, textArea, type TextArea } from "./textAreas";
import { useFilterState } from "@/shared/filterState";

const SIZE = 25;
export const LANGUAGES_PATH = "/settings?tab=languages";
type Filter = "all" | "missing" | "changed";

const ALL_KEYS = (): string[] => byArea(Object.keys(DICTIONARIES.pl));

/** Tekst klucza w języku tak, jak go widzi użytkownik (nadpisanie, słownik z kodu), bez cofania do polskiego. */
function own(lang: string, key: string): string {
  return getOverrides()[lang]?.[key] ?? DICTIONARIES[lang]?.[key] ?? "";
}

/** Wybór z widoczną etykietą: przycisk z bieżącą wartością i okno z szukaniem (języki, miejsca w aplikacji). */
function LanguagePick({ label, value, choices, onChange }: { label: string; value: string; choices: { value: string; label: string }[]; onChange: (v: string) => void }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-sm text-muted">{label}</span>
      <ChoiceField modal label={label} value={value} choices={choices} onChange={onChange} />
    </div>
  );
}

function useRun() {
  const [error, setError] = useState<string | null>(null);
  const run = async (job: () => Promise<unknown>): Promise<boolean> => {
    setError(null);
    try {
      await job();
      return true;
    } catch (e) {
      setError(humanMessage(e));
      return false;
    }
  };
  return { error, run };
}

/** Zakładka Ustawień „Języki”: lista języków, dwa główne i edycja tekstów obok języka wzorcowego. */
export function LanguagesTab() {
  const t = useT();
  const languages = useLanguages();
  const [params, setParams] = useSearchParams();
  const { error, run } = useRun();
  const [removing, setRemoving] = useState<Language | null>(null);
  const keys = useMemo(ALL_KEYS, []);
  const editing = languages.some((l) => l.code === params.get("texts")) ? params.get("texts")! : "pl";
  const edit = (code: string) => {
    setParams({ tab: "languages", texts: code }, { replace: true });
    document.getElementById("settings-texts")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const first = languages.find((l) => l.slot === 1)?.code ?? "pl";
  const second = languages.find((l) => l.slot === 2)?.code ?? "en";
  const choices = languages.map((l) => ({ value: l.code, label: l.name }));
  const done = (code: string) => keys.filter((k) => own(code, k) !== "").length;

  return (
    <>
      {error && <Alert>{error}</Alert>}
      <Card
        title={t("langs.list")}
        icon={Languages}
        collapseKey="settings-languages"
        actions={
          <Button variant="primary" onClick={() => setParams({ tab: "languages", lang: "new" })}>
            <Plus size={14} aria-hidden />
            {t("langs.add")}
          </Button>
        }
      >
        <ul className="flex flex-col divide-y divide-border" aria-label={t("langs.list")}>
          {languages.map((l) => (
            <li key={l.code} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
              <span className="font-medium">{l.name}</span>
              <span className="font-mono text-xs text-muted">{l.code}</span>
              {l.slot && <span className="rounded bg-accent/15 px-1.5 text-xs text-accent">{t("langs.main.badge")} {l.slot}</span>}
              {l.builtin && <span className="rounded bg-raised px-1.5 text-xs text-muted">{t("langs.builtin")}</span>}
              {!l.builtin && <span className="text-xs text-muted">{t("langs.progress", { done: done(l.code), total: keys.length })}</span>}
              <span className="ml-auto flex gap-1">
                <Button variant="ghost" aria-label={t("langs.edit_texts", { name: l.name })} title={t("langs.edit_texts", { name: l.name })} onClick={() => edit(l.code)}>
                  <PenLine size={14} aria-hidden />
                </Button>
                {!l.builtin && (
                  <Button variant="ghost" aria-label={t("langs.remove", { name: l.name })} title={t("langs.remove", { name: l.name })} onClick={() => setRemoving(l)}>
                    <Trash2 size={14} aria-hidden />
                  </Button>
                )}
              </span>
            </li>
          ))}
        </ul>
        <h3 className="text-sm font-semibold">{t("langs.main")}</h3>
        <div className="flex flex-wrap gap-6">
          <LanguagePick label={t("langs.main.first")} value={first} choices={choices} onChange={(v) => void run(() => setMainLanguages(v, v === second ? first : second))} />
          <LanguagePick label={t("langs.main.second")} value={second} choices={choices} onChange={(v) => void run(() => setMainLanguages(v === first ? second : first, v))} />
        </div>
        <p className="text-xs text-muted">{t("langs.main.hint")}</p>
      </Card>
      <TextsCard key={editing} lang={editing} onLang={edit} keys={keys} onError={run} />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("langs.remove.title", { name: removing?.name ?? "" })}
        message={t("langs.remove.message")}
        confirmLabel={t("common.delete")}
        onConfirm={async () => {
          const code = removing?.code ?? "";
          setRemoving(null);
          if ((await run(() => removeLanguage(code))) && editing === code) setParams({ tab: "languages" }, { replace: true });
        }}
      />
    </>
  );
}

/** Teksty aplikacji: etykieta pola to tekst w języku wzorcowym, pole to tekst w edytowanym języku. */
function TextsCard({ lang, onLang, keys, onError }: { lang: string; onLang: (code: string) => void; keys: string[]; onError: (job: () => Promise<unknown>) => Promise<boolean> }) {
  const t = useT();
  const languages = useLanguages();
  const choices = languages.map((l) => ({ value: l.code, label: l.name }));
  const fallbackRef = lang === "pl" ? "en" : "pl";
  const [refLang, setRefLang] = useState(fallbackRef);
  const reference = refLang !== lang && languages.some((l) => l.code === refLang) ? refLang : fallbackRef;
  const [query, setQuery] = useFilterState("texts.query", "");
  const [filter, setFilter] = useFilterState<Filter>("texts.filter", DICTIONARIES[lang] ? "all" : "missing");
  const [area, setArea] = useFilterState<TextArea | "">("texts.area", "");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(SIZE);
  const over = getOverrides()[lang] ?? {};

  const q = query.trim().toLowerCase();
  const rows = keys.filter((k) => {
    if (filter === "changed" && !(k in over)) return false;
    if (filter === "missing" && own(lang, k) !== "") return false;
    if (area && textArea(k) !== area) return false;
    if (!q) return true;
    // klucz nie jest pokazywany, ale szukanie po nim zostaje (wklejony z błędu albo dokumentacji)
    return [k, own(lang, k), own(reference, k), DICTIONARIES.pl[k] ?? ""].some((x) => x.toLowerCase().includes(q));
  });
  const here = Math.min(page, Math.max(1, Math.ceil(rows.length / size)));
  const shown = rows.slice((here - 1) * size, here * size);
  const original = (k: string) => DICTIONARIES[lang]?.[k] ?? "";

  return (
    <Card title={t("langs.texts")} icon={Type} collapseKey="settings-texts">
      <div id="settings-texts" className="flex flex-wrap gap-6">
        <LanguagePick label={t("langs.texts.language")} value={lang} choices={choices} onChange={(v) => (onLang(v), setPage(1))} />
        <LanguagePick label={t("langs.texts.reference_language")} value={reference} choices={choices.filter((c) => c.value !== lang)} onChange={setRefLang} />
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <TextField className="min-w-60 flex-1" label={t("langs.texts.search")} value={query} onCommit={(v) => (setQuery(v), setPage(1))} />
        <LanguagePick
          label={t("langs.texts.area")}
          value={area}
          onChange={(v) => (setArea(v as TextArea | ""), setPage(1))}
          choices={[{ value: "", label: t("langs.texts.area.all") }, ...TEXT_AREAS.map((a) => ({ value: a, label: t(`langs.area.${a}`) }))]}
        />
        <Segmented<Filter>
          label={t("langs.texts.filter")}
          value={filter}
          onChange={(v) => (setFilter(v), setPage(1))}
          options={[
            { value: "all", label: t("langs.texts.filter.all") },
            { value: "missing", label: t("langs.texts.filter.missing") },
            { value: "changed", label: t("langs.texts.filter.changed") },
          ]}
        />
      </div>
      <p className="text-xs text-muted">{t("langs.texts.hint")}</p>
      {shown.length === 0 && <p className="text-sm text-muted">{t("langs.texts.empty")}</p>}
      <ul className="flex flex-col gap-4">
        {shown.map((k, i) => {
          const label = own(reference, k) || DICTIONARIES.pl[k] || k;
          const value = own(lang, k);
          // nagłówek miejsca w aplikacji na początku strony i przy każdej zmianie obszaru
          const place = textArea(k);
          const heading = i === 0 || textArea(shown[i - 1] ?? "") !== place;
          return (
            <li key={`${lang}:${k}:${over[k] ?? ""}`} className="flex flex-col gap-1">
              {heading && <h3 className="border-b border-border pb-1 text-sm font-semibold">{t(`langs.area.${place}`)}</h3>}
              <TextField
                label={label}
                value={value}
                rows={label.length > 90 || value.length > 90 ? 3 : 1}
                onCommit={(v) => {
                  if (v === value) return;
                  void onError(() => (v === original(k) || v === "" ? resetText(lang, k) : saveText(lang, k, v)));
                }}
              />
              {k in over && original(k) !== "" && (
                <span>
                  <Button variant="ghost" onClick={() => void onError(() => resetText(lang, k))}>
                    {t("langs.texts.reset")}
                  </Button>
                </span>
              )}
            </li>
          );
        })}
      </ul>
      <Pagination kind="rows" page={here} size={size} total={rows.length} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} label={t("langs.texts.page")} />
    </Card>
  );
}

/** Podwidok dodawania języka: wybór z popularnych albo własny kod i nazwa, opcjonalnie jako drugi główny. */
export function AddLanguagePage() {
  const t = useT();
  const navigate = useNavigate();
  const languages = useLanguages();
  const { error, run } = useRun();
  const [query, setQuery] = useState("");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [main, setMain] = useState(false);
  const [busy, setBusy] = useState(false);
  const [missing, setMissing] = useState(false);
  const taken = new Set(languages.map((l) => l.code.toLowerCase()));
  const q = query.trim().toLowerCase();
  const suggestions = COMMON_LANGUAGES.filter((l) => !taken.has(l.code.toLowerCase()) && (!q || l.code.toLowerCase().startsWith(q) || l.name.toLowerCase().includes(q)));
  const first = languages.find((l) => l.slot === 1)?.code ?? "pl";

  const submit = async () => {
    const c = code.trim();
    const n = name.trim();
    setMissing(!c || !n);
    if (!c || !n) return;
    setBusy(true);
    const ok = await run(async () => {
      await addLanguage(c, n);
      if (main) await setMainLanguages(first, c);
    });
    setBusy(false);
    if (ok) navigate(`${LANGUAGES_PATH}&texts=${encodeURIComponent(c)}`, { replace: true });
  };

  return (
    <FormPage
      title={t("langs.add")}
      crumbs={[
        { label: t("nav.settings"), to: "/settings" },
        { label: t("langs.tab"), to: LANGUAGES_PATH },
      ]}
      cancelTo={LANGUAGES_PATH}
      onSubmit={submit}
      submitLabel={t("langs.add.button")}
      busy={busy}
      errors={[error, missing ? t("langs.add.missing") : null].filter(Boolean)}
    >
      <InputField label={t("langs.add.search")} value={query} onChange={setQuery} />
      <div className="flex flex-col gap-2">
        <span className="text-sm text-muted">{t("langs.add.suggestions")}</span>
        {suggestions.length === 0 ? (
          <p className="text-sm text-muted">{t("langs.add.none")}</p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-3 lg:grid-cols-4" aria-label={t("langs.add.suggestions")}>
            {suggestions.map((l) => (
              <li key={l.code}>
              <button
                type="button"
                aria-pressed={code === l.code}
                onClick={() => (setCode(l.code), setName(l.name), setMissing(false))}
                className={`flex w-full items-center justify-between gap-2 rounded-md border px-3 py-2 text-left text-sm ${code === l.code ? "border-accent bg-accent/15" : "border-border hover:bg-raised"}`}
              >
                <span>{l.name}</span>
                <span className="font-mono text-xs text-muted">{l.code}</span>
              </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <InputField label={t("langs.add.code")} value={code} onChange={setCode} maxLength={20} />
        <InputField label={t("langs.add.name")} value={name} onChange={setName} maxLength={80} />
      </div>
      <Switch checked={main} onChange={setMain} label={t("langs.add.main")} />
    </FormPage>
  );
}
