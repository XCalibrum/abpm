// SPDX-License-Identifier: LicenseRef-ABPM
import { Languages, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Alert, Button, Card, ChoiceField, Pagination, Switch, TextField } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { DICTIONARIES, getOverrides, useLanguages, useT } from "@/shared/i18n";
import { addLanguage, removeLanguage, resetText, saveText, setMainLanguages } from "@/shared/translations";

const SIZE = 25;

/** Języki i teksty: dwa języki główne, własne języki i edycja każdego tekstu aplikacji. Tylko dla `settings.manage`. */
export function LanguagesCard() {
  const t = useT();
  const languages = useLanguages();
  const [error, setError] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [editing, setEditing] = useState("pl");
  const [query, setQuery] = useState("");
  const [changedOnly, setChangedOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(SIZE);

  const first = languages.find((l) => l.slot === 1)?.code ?? "pl";
  const second = languages.find((l) => l.slot === 2)?.code ?? "en";
  const choices = languages.map((l) => ({ value: l.code, label: l.name }));
  const lang = languages.some((l) => l.code === editing) ? editing : "pl";
  const over = getOverrides()[lang] ?? {};
  const run = async (job: () => Promise<unknown>) => {
    setError(null);
    try {
      await job();
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const keys = useMemo(() => Object.keys(DICTIONARIES.pl).sort(), []);
  const q = query.trim().toLowerCase();
  const rows = keys.filter((k) => {
    if (changedOnly && !(k in over)) return false;
    if (!q) return true;
    const own = over[k] ?? DICTIONARIES[lang]?.[k] ?? "";
    return k.toLowerCase().includes(q) || own.toLowerCase().includes(q) || (DICTIONARIES.pl[k] ?? "").toLowerCase().includes(q);
  });
  const here = Math.min(page, Math.max(1, Math.ceil(rows.length / size)));
  const shown = rows.slice((here - 1) * size, here * size);

  return (
    <Card title={t("langs.title")} icon={Languages} collapseKey="settings-languages">
      {error && <Alert>{error}</Alert>}
      <h3 className="text-sm font-semibold">{t("langs.main")}</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <ChoiceField label={t("langs.main.first")} value={first} choices={choices} onChange={(v) => void run(() => setMainLanguages(v, v === second ? first : second))} />
        <ChoiceField label={t("langs.main.second")} value={second} choices={choices} onChange={(v) => void run(() => setMainLanguages(v === first ? second : first, v))} />
      </div>
      <p className="text-xs text-muted">{t("langs.main.hint")}</p>

      <h3 className="text-sm font-semibold">{t("langs.add")}</h3>
      <div className="flex flex-wrap items-end gap-3">
        <TextField label={t("langs.add.code")} value={code} onCommit={setCode} />
        <TextField label={t("langs.add.name")} value={name} onCommit={setName} />
        <Button
          disabled={!code.trim() || !name.trim()}
          onClick={() => void run(async () => {
            await addLanguage(code.trim(), name.trim());
            setCode("");
            setName("");
          })}
        >
          {t("langs.add.button")}
        </Button>
      </div>
      <ul className="flex flex-wrap gap-2">
        {languages.map((l) => (
          <li key={l.code} className="flex items-center gap-2 rounded border border-border px-2 py-1 text-sm">
            <span>{l.name}</span>
            <span className="text-xs text-muted">{l.code}{l.builtin ? ` · ${t("langs.builtin")}` : ""}</span>
            {!l.builtin && l.slot === null && (
              <Button variant="ghost" aria-label={t("langs.remove", { name: l.name })} onClick={() => void run(() => removeLanguage(l.code))}>
                <Trash2 size={14} aria-hidden />
              </Button>
            )}
          </li>
        ))}
      </ul>

      <h3 className="text-sm font-semibold">{t("langs.texts")}</h3>
      <div className="flex flex-wrap items-end gap-3">
        <ChoiceField label={t("langs.texts.language")} value={lang} choices={choices} onChange={(v) => (setEditing(v), setPage(1))} />
        <TextField label={t("langs.texts.search")} value={query} onCommit={(v) => (setQuery(v), setPage(1))} />
        <Switch checked={changedOnly} onChange={(v) => (setChangedOnly(v), setPage(1))} label={t("langs.texts.changed")} />
      </div>
      <p className="text-xs text-muted">{t("langs.texts.hint")}</p>
      {shown.length === 0 && <p className="text-sm text-muted">{t("langs.texts.empty")}</p>}
      <ul className="flex flex-col gap-3">
        {shown.map((k) => (
          <li key={`${lang}:${k}:${over[k] ?? ""}`} className="flex flex-col gap-1">
            <TextField
              label={k}
              value={over[k] ?? DICTIONARIES[lang]?.[k] ?? ""}
              placeholder={DICTIONARIES.pl[k]}
              onCommit={(v) => {
                const original = DICTIONARIES[lang]?.[k] ?? "";
                if (v === (over[k] ?? original)) return;
                void run(() => (v === original || v === "" ? resetText(lang, k) : saveText(lang, k, v)));
              }}
            />
            {lang !== "pl" && <p className="text-xs text-muted">{t("langs.texts.reference", { text: DICTIONARIES.pl[k] ?? "" })}</p>}
            {k in over && (
              <Button variant="ghost" onClick={() => void run(() => resetText(lang, k))}>
                {t("langs.texts.reset")}
              </Button>
            )}
          </li>
        ))}
      </ul>
      <Pagination kind="rows" page={here} size={size} total={rows.length} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} label={t("langs.texts.page")} />
    </Card>
  );
}
