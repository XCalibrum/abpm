// SPDX-License-Identifier: LicenseRef-ABPM
import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { ChoiceList, type Choice } from "./ChoiceList";
import { Modal } from "./Modal";

/** do tylu opcji wybór jest w miejscu (lista radiowa); powyżej — okno z szukaniem */
const INLINE_MAX = 5;
/** wierszy listy rysowanych naraz w oknie; resztę dostawia „Pokaż więcej” */
const PAGE = 50;

/**
 * Jednokrotny wybór z listy, która może urosnąć (AGENT-COMMON §7: wybór zawsze z `design_system`).
 * Do 5 opcji — lista radiowa w miejscu; więcej — przycisk z bieżącą wartością i okno z szukaniem po nazwie
 * oraz doświetlaniem dalszych wierszy. Wartość `null` = nic nie wybrane (albo opcja pusta).
 */
export function ChoiceField({ label, choices, value, onChange, modal = false, buttonLabel }: { label: string; choices: Choice[]; value: string | null; onChange: (v: string) => void; /** zawsze okno z szukaniem, także przy kilku opcjach */ modal?: boolean; /** napis przycisku, gdy nic nie wybrano */ buttonLabel?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [shown, setShown] = useState(PAGE);
  const needle = q.trim().toLowerCase();
  const found = useMemo(() => (needle ? choices.filter((c) => `${c.label} ${typeof c.detail === "string" ? c.detail : ""}`.toLowerCase().includes(needle)) : choices), [choices, needle]);
  const page = found.slice(0, shown);
  if (!modal && choices.length <= INLINE_MAX) return <ChoiceList label={label} value={value} choices={choices} onChange={onChange} />;
  const current = choices.find((c) => c.value === value);
  return (
    <div className="space-y-1">
      <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
        <Search size={14} aria-hidden className="shrink-0" />
        <span className="min-w-0 whitespace-normal break-words">{current ? current.label : (buttonLabel ?? t("choice.none"))}</span>
      </Button>
      <Modal open={open} onOpenChange={setOpen} title={label}>
        <div className="space-y-3">
          <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
            <Search size={14} aria-hidden className="text-muted" />
            <input
              aria-label={t("picker.search")}
              placeholder={t("picker.search")}
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setShown(PAGE);
              }}
              className="min-w-0 flex-1 bg-transparent text-sm outline-none"
            />
          </label>
          {page.length === 0 ? (
            <p className="text-sm text-muted">{t("picker.no_results")}</p>
          ) : (
            <ChoiceList
              label={label}
              value={value}
              choices={page}
              onChange={(v) => {
                onChange(v);
                setOpen(false);
              }}
            />
          )}
          {found.length > page.length && (
            <div className="flex items-center justify-between gap-2 text-xs text-muted">
              <span>{t("choice.shown", { shown: page.length, total: found.length })}</span>
              <Button variant="ghost" onClick={() => setShown(shown + PAGE)}>{t("choice.more")}</Button>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}
