// SPDX-License-Identifier: LicenseRef-ABPM
import { InfoTip, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { ControlArg } from "./servicesApi";

/** Które argumenty operacji sterują (bariera na obce dane). Zapisujemy tylko to, co różni się od zgadywania. */
export function ControlArgsField({ args, value, onChange }: { args: ControlArg[]; value: Record<string, boolean>; onChange: (next: Record<string, boolean>) => void }) {
  const t = useT();
  if (!args.length) return null;
  const set = (arg: ControlArg, on: boolean) => {
    const rest = Object.fromEntries(Object.entries(value).filter(([path]) => path !== arg.path));
    onChange(on === (arg.guessed !== null) ? rest : { ...rest, [arg.path]: on });
  };
  return (
    <section className="space-y-2 border-t border-border pt-4" aria-label={t("svc.control")}>
      <h3 className="flex items-center gap-2 text-sm font-medium">
        {t("svc.control")}
        <InfoTip text={t("svc.control.info")} />
      </h3>
      {args.map((arg) => (
        <div key={arg.path} className="flex flex-wrap items-center gap-2">
          <Switch checked={value[arg.path] ?? arg.guessed !== null} onChange={(on) => set(arg, on)} label={arg.path} />
          {arg.guessed !== null && <span className="text-xs text-muted">{t("svc.control.guessed")}</span>}
        </div>
      ))}
    </section>
  );
}
