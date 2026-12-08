// SPDX-License-Identifier: LicenseRef-ABPM
import { Database } from "lucide-react";
import { useState } from "react";
import { Card, PickerField, Segmented, Switch, type PickerSource } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { SkillInput } from "./agentsApi";

const OBJECT_SOURCE: PickerSource<{ id: string; name: string; folder_id?: string | null }> = { path: "/objects", folderScope: "objects", toItem: (o) => ({ id: o.id, label: o.name, folder_id: o.folder_id }) };

type AbpmData = NonNullable<SkillInput["abpm_data"]>;

/** „Dane z ABPM” skilla: agent z tym skillem szuka znaczeniowo w rekordach obiektów (wszystkich albo wybranych). */
export function SkillAbpmDataCard({ value, onChange }: { value: AbpmData | undefined; onChange: (next: AbpmData) => void }) {
  const t = useT();
  const data = value ?? { enabled: false, objects: [] };
  const set = (patch: Partial<AbpmData>) => onChange({ ...data, ...patch });
  const [chosen, setChosen] = useState(data.objects.length > 0);
  return (
    <Card title={t("agent.abpm_data")} collapseKey="skill.abpm_data" icon={Database}>
      <Switch checked={data.enabled} onChange={(enabled) => set({ enabled })} label={t("agent.abpm_data.switch")} />
      <p className="text-xs text-muted">{t("agent.abpm_data.hint")}</p>
      {data.enabled && (
        <>
          <Segmented
            label={t("agent.abpm_data")}
            value={chosen ? "chosen" : "all"}
            onChange={(v) => {
              setChosen(v === "chosen");
              if (v === "all") set({ objects: [] });
            }}
            options={[
              { value: "all", label: t("agent.abpm_data.all") },
              { value: "chosen", label: t("agent.abpm_data.chosen") },
            ]}
          />
          {chosen && <PickerField label={t("agent.abpm_data.chosen")} source={OBJECT_SOURCE} value={data.objects} onChange={(objects) => set({ objects })} empty={<p className="text-sm text-muted">{t("empty.objects")}</p>} addLabel={t("picker.add")} />}
        </>
      )}
    </Card>
  );
}
