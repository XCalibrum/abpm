// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, X } from "lucide-react";
import { useCallback, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Button, GROUP_SOURCE, InfoTip, Modal, PERSON_SOURCE, PickerBody, Segmented, Switch, toggleRows, usePage, type PickerSource } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { useT } from "@/shared/i18n";
import type { Assignees } from "./processApi";

type Kind = "users" | "groups";

/** Nazwy wybranych elementów: pamięta widziane w oknie, brakujące dociąga po `ids`. */
function useNames<T>(source: PickerSource<T>, ids: string[], enabled: boolean) {
  const names = useRef(new Map<string, string>());
  const [, bump] = useState(0);
  const remember = useCallback(
    (rows: T[]) => {
      for (const r of rows) {
        const i = source.toItem(r);
        names.current.set(i.id, i.label);
      }
      bump((n) => n + 1);
    },
    [source],
  );
  const missing = ids.filter((id) => !names.current.has(id)).join(",");
  usePage(source, { ids: missing, limit: 200 }, !enabled || !missing, remember);
  return { names: names.current, remember };
}

/** Parametr wejściowy procesu typu „Użytkownik” albo „Grupa”, z którego krok bierze osoby. */
export interface PeopleParam {
  key: string;
  label: string;
}

/** Komu poza osobami z dostępem do procesu pokazać zadanie: osoby i grupy z jednego okna albo z parametrów procesu,
 * opcjonalnie tylko im i osobno każdej osobie (`split`, tylko zadanie manualne). */
export function AssigneesField({ value, onChange, params = [], canSplit = false }: { value: Assignees; onChange: (next: Assignees) => void; params?: PeopleParam[]; canSplit?: boolean }) {
  const t = useT();
  const { allows } = useAccess();
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<Kind>("users");
  const users = useNames(PERSON_SOURCE, value.user_ids, true);
  const groups = useNames(GROUP_SOURCE, value.group_ids, true);
  const sources = value.sources ?? [];
  const none = value.user_ids.length === 0 && value.group_ids.length === 0 && sources.length === 0;
  const toggleSource = (src: string, on: boolean) => onChange({ ...value, sources: on ? [...sources.filter((x) => x !== src), src] : sources.filter((x) => x !== src) });
  const toggle = (key: "user_ids" | "group_ids") => (id: string, on: boolean) =>
    onChange({ ...value, [key]: on ? [...value[key].filter((x) => x !== id), id] : value[key].filter((x) => x !== id) });
  const usersSel = useMemo(() => new Set(value.user_ids), [value.user_ids]);
  const groupsSel = useMemo(() => new Set(value.group_ids), [value.group_ids]);
  const chosen = [
    ...value.user_ids.map((id) => ({ key: `u${id}`, id, name: users.names.get(id) ?? id, remove: () => toggle("user_ids")(id, false) })),
    ...value.group_ids.map((id) => ({ key: `g${id}`, id, name: groups.names.get(id) ?? id, remove: () => toggle("group_ids")(id, false) })),
  ];
  return (
    <section aria-label={t("task.assignees")} className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-1 text-sm font-semibold">
          {t("task.assignees")}
          <InfoTip text={t("task.assignees_hint")} />
        </h3>
        <Button onClick={() => setOpen(true)}>
          <Plus size={14} aria-hidden />
          {t("task.assignees_add")}
        </Button>
      </div>
      <span className="block text-xs text-muted">{t("picker.chosen", { count: chosen.length })}</span>
      {chosen.length > 0 && (
        <ul aria-label={t("task.assignees")} className="divide-y divide-border">
          {chosen.map((c) => (
            <li key={c.key} className="flex items-center gap-2 py-1.5 text-sm">
              <span className="min-w-0 flex-1 break-words">{c.name}</span>
              <button type="button" aria-label={t("picker.remove", { name: c.name })} onClick={c.remove} className="grid h-6 w-6 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
                <X size={14} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      {params.length > 0 && (
        <div className="space-y-1">
          <span className="flex items-center gap-1 text-sm text-muted">
            {t("task.assignees_params")}
            <InfoTip text={t("task.assignees_params_hint")} />
          </span>
          {params.map((p) => (
            <Switch key={p.key} checked={sources.includes(`input:${p.key}`)} onChange={(on) => toggleSource(`input:${p.key}`, on)} label={p.label} />
          ))}
        </div>
      )}
      {!none && (
        <div className="flex items-center gap-1">
          <Switch checked={value.only} onChange={(only) => onChange({ ...value, only })} label={t("task.assignees_only")} />
          <InfoTip text={t("task.assignees_only_hint")} />
        </div>
      )}
      {!none && canSplit && (
        <div className="flex items-center gap-1">
          <Switch checked={!!value.split} onChange={(split) => onChange({ ...value, split })} label={t("task.assignees_split")} />
          <InfoTip text={t("task.assignees_split_hint")} />
        </div>
      )}
      <Modal open={open} onOpenChange={setOpen} title={t("task.assignees")}>
        <div className="space-y-3">
          <Segmented
            label={t("task.assignees")}
            value={kind}
            onChange={setKind}
            options={[
              { value: "users", label: t("task.assignees_users") },
              { value: "groups", label: t("task.assignees_groups") },
            ]}
          />
          {kind === "users" ? (
            <PickerBody key="users" source={PERSON_SOURCE} render={toggleRows(PERSON_SOURCE, usersSel, {}, toggle("user_ids"))} remember={users.remember} />
          ) : (
            <>
              <PickerBody key="groups" source={GROUP_SOURCE} render={toggleRows(GROUP_SOURCE, groupsSel, {}, toggle("group_ids"))} remember={groups.remember} />
              {allows("user.manage") && (
                <Link to="/config/users/groups/new" className="link text-sm">
                  {t("group.new")}
                </Link>
              )}
            </>
          )}
        </div>
      </Modal>
    </section>
  );
}
