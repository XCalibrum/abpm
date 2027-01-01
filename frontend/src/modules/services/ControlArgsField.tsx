// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Card, Switch } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { ControlArg } from "./servicesApi";

const MODES = ["off", "warn", "block"];

/** Które argumenty operacji sterują (bariera na obce dane). Zapisujemy tylko to, co różni się od zgadywania. */
export function ControlArgsField({ args, value, onChange }: { args: ControlArg[]; value: Record<string, boolean>; onChange: (next: Record<string, boolean>) => void }) {
  const t = useT();
  const [mode, setMode] = useState<string | null>(null);
  const any = args.length > 0;
  useEffect(() => {
    if (!any) return;
    api<{ items: { key: string; value: unknown }[] }>("/settings").then(
      (r) => setMode(String(r.items.find((i) => i.key === "immunity.barrier")?.value ?? "")),
      () => undefined,
    );
  }, [any]);
  if (!any) return null;
  const isOn = (arg: ControlArg) => value[arg.path] ?? arg.guessed !== null;
  const set = (arg: ControlArg, on: boolean) => {
    const rest = Object.fromEntries(Object.entries(value).filter(([path]) => path !== arg.path));
    onChange(on === (arg.guessed !== null) ? rest : { ...rest, [arg.path]: on });
  };
  return (
    <Card title={t("svc.control")} initialCollapsed summary={args.filter(isOn).map((a) => a.path).join(", ") || undefined} className="bg-bg">
      <p className="text-sm text-muted">{t("svc.control.info")}</p>
      {mode && MODES.includes(mode) && (
        <p className="text-sm text-muted">
          {t(`svc.control.mode.${mode}`)}{" "}
          <Link to="/settings?tab=processes" className="link">
            {t("svc.control.change")}
          </Link>
        </p>
      )}
      {args.map((arg) => (
        <div key={arg.path} className="flex flex-wrap items-center gap-2">
          <Switch checked={isOn(arg)} onChange={(on) => set(arg, on)} label={arg.path} />
          {arg.guessed !== null && <span className="text-xs text-muted">{t("svc.control.guessed")}</span>}
        </div>
      ))}
    </Card>
  );
}
