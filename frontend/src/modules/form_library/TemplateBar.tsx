// SPDX-License-Identifier: LicenseRef-ABPM
import { BookmarkPlus, Check, FileText, Globe, Lock, Undo2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Modal } from "@/modules/design_system";
import type { Form, Values } from "@/modules/forms";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { applyTemplate, fillable, fitsOf, templateValues, type Template, type TemplateSummary } from "./model";
import { TemplatePicker } from "./TemplatePicker";

const SMALL = "h-7 gap-1.5 px-2 text-xs";

/**
 * Szablony zadania: „Szablon” wypełnia pola, zakładka zapisuje bieżące dane jako nowy szablon. Przyciski dostaje
 * `children` i wstawia je w pierwszy wiersz formularza (bez `children` stoją we własnym). Nazwę i widoczność
 * podaje się w oknie, a osobna linijka nad formularzem pojawia się tylko przy komunikacie albo błędzie.
 */
export function TemplateBar({ form, values, onApply, children }: { form: Form; values: Values; onApply: (values: Values) => void; children?: (tools: ReactNode) => ReactNode }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [shared, setShared] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; undo?: Values } | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (fillable(form).length === 0) return <>{children?.(null)}</>;
  const current = templateValues(form, values);
  const count = Object.keys(current).length;

  const pick = async (item: TemplateSummary) => {
    setPicking(false);
    setError(null);
    try {
      const applied = applyTemplate(form, values, await api<Template>(`/form-templates/${item.id}`));
      onApply(applied.values);
      setNote({ text: t("forms_lib.applied", { name: item.name, count: applied.filled }), undo: values });
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const save = async () => {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api("/form-templates", { method: "POST", body: { name: name.trim(), visibility: shared ? "public" : "private", form, values: current } });
      setSaving(false);
      setNote({ text: t("forms_lib.saved", { name: name.trim() }) });
      setName("");
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const tools = (
    <div className="flex items-center gap-1">
      <Button variant="ghost" className={SMALL} onClick={() => setPicking(true)}>
        <FileText size={13} aria-hidden />
        {t("forms_lib.use")}
      </Button>
      <Button
        variant="ghost"
        className={SMALL}
        disabled={count === 0}
        title={t(count === 0 ? "forms_lib.save_empty" : "forms_lib.save_as")}
        aria-label={t("forms_lib.save_as")}
        onClick={() => {
          setNote(null);
          setError(null);
          setSaving(true);
        }}
      >
        <BookmarkPlus size={14} aria-hidden />
      </Button>
    </div>
  );

  return (
    <div className="space-y-1">
      {note && (
        <span role="status" className="flex items-center gap-1 text-xs text-muted">
          {note.text}
          {note.undo && (
            <Button
              variant="ghost"
              className={SMALL}
              onClick={() => {
                onApply(note.undo!);
                setNote(null);
              }}
            >
              <Undo2 size={13} aria-hidden />
              {t("forms_lib.undo")}
            </Button>
          )}
        </span>
      )}
      {error && !saving && <p className="text-right text-xs text-danger">{error}</p>}
      {children ? children(tools) : tools && <div className="flex justify-end">{tools}</div>}
      <Modal open={saving} onOpenChange={setSaving} title={t("forms_lib.save_as")} icon={BookmarkPlus}>
        <div className="space-y-3">
          <input
            // eslint-disable-next-line jsx-a11y/no-autofocus
            autoFocus
            aria-label={t("forms_lib.name")}
            placeholder={t("forms_lib.name")}
            value={name}
            maxLength={120}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              // okno jest w drzewie formularza zadania: Enter zapisuje szablon, nie wysyła zadania
              e.preventDefault();
              void save();
            }}
            className="w-full rounded-md border border-field bg-transparent px-3 py-1.5 text-sm outline-none focus:border-accent"
          />
          {error && <p className="text-sm text-danger">{error}</p>}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button variant="ghost" aria-pressed={shared} title={t("forms_lib.share_hint")} onClick={() => setShared(!shared)}>
              {shared ? <Globe size={14} aria-hidden /> : <Lock size={14} aria-hidden />}
              {t(shared ? "visibility.public" : "visibility.private")}
            </Button>
            <Button variant="primary" busy={busy} disabled={!name.trim()} onClick={() => void save()}>
              <Check size={14} aria-hidden />
              {t("agent.create")}
            </Button>
          </div>
        </div>
      </Modal>
      <TemplatePicker open={picking} onOpenChange={setPicking} fits={fitsOf(form)} onPick={(item) => void pick(item)} />
    </div>
  );
}
