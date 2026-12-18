// SPDX-License-Identifier: LicenseRef-ABPM
import { Power } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Card, Switch } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Autostart {
  supported: boolean;
  enabled: boolean;
  kind: string | null;
  note: string | null;
}

/** Autostart po restarcie komputera. Stan czytany z systemu, więc pokazuje też autostart dodany wcześniej. */
export function AutostartCard() {
  const t = useT();
  const allowed = useCurrentUser().can("server.execute");
  const [state, setState] = useState<Autostart | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!allowed) return;
    api<Autostart>("/autostart").then(setState, () => setState(null));
  }, [allowed]);
  if (!allowed || !state?.supported) return null;
  const change = async (enabled: boolean) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const r = await api<Autostart>("/autostart", { method: "PUT", body: { enabled } });
      setState(r);
      if (!enabled && r.enabled) setError(t("settings.autostart.still_on"));
      else if (r.note) setMessage(t(`settings.autostart.${r.note}`));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title={t("settings.autostart")} icon={Power} collapseKey="settings-autostart">
      <Switch checked={state.enabled} disabled={busy} onChange={(on) => void change(on)} label={t("settings.autostart.label")} />
      {message && <p className="text-sm">{message}</p>}
      {error && <Alert>{error}</Alert>}
    </Card>
  );
}
