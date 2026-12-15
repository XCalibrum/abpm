// SPDX-License-Identifier: LicenseRef-ABPM
import { Link } from "react-router-dom";
import { GROUP_SOURCE, PERSON_SOURCE, PickerField, Switch } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { useT } from "@/shared/i18n";
import type { Assignees } from "./processApi";

/** Komu poza osobami z dostępem do procesu pokazać zadanie: osoby i grupy, opcjonalnie tylko im. */
export function AssigneesField({ value, onChange }: { value: Assignees; onChange: (next: Assignees) => void }) {
  const t = useT();
  const { allows } = useAccess();
  const none = value.user_ids.length === 0 && value.group_ids.length === 0;
  return (
    <section aria-label={t("task.assignees")} className="space-y-3">
      <div>
        <h3 className="text-sm font-semibold">{t("task.assignees")}</h3>
        <p className="text-xs text-muted">{t("task.assignees_hint")}</p>
      </div>
      <PickerField
        label={t("task.assignees_users")}
        source={PERSON_SOURCE}
        value={value.user_ids}
        onChange={(user_ids) => onChange({ ...value, user_ids })}
        empty={<p className="text-sm text-muted">{t("empty.people")}</p>}
        addLabel={t("task.assignees_add_user")}
        modalOnly
      />
      <PickerField
        label={t("task.assignees_groups")}
        source={GROUP_SOURCE}
        value={value.group_ids}
        onChange={(group_ids) => onChange({ ...value, group_ids })}
        empty={
          <p className="text-sm text-muted">
            {t("empty.groups")} {allows("user.manage") && <Link to="/config/groups/new" className="link">{t("group.new")}</Link>}
          </p>
        }
        addLabel={t("task.assignees_add_group")}
        modalOnly
      />
      {!none && (
        <div>
          <Switch checked={value.only} onChange={(only) => onChange({ ...value, only })} label={t("task.assignees_only")} />
          <p className="pl-11 text-xs text-muted">{t("task.assignees_only_hint")}</p>
        </div>
      )}
    </section>
  );
}
