// SPDX-License-Identifier: LicenseRef-ABPM
import { Mic } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, ConfirmDialog } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { VOICE_CHANGED, voiceStatus, type VoiceStatus } from "./api";

/** Ustawienia: dodatek XBPM Voice (instalacja, stan, usunięcie). */
export function VoiceCard() {
  const t = useT();
  const [status, setStatus] = useState<VoiceStatus | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);
  const load = useCallback(
    () =>
      voiceStatus().then(
        (next) => {
          setStatus((prev) => {
            if (prev && prev.installed !== next.installed) window.dispatchEvent(new Event(VOICE_CHANGED));
            return next;
          });
        },
        (e: unknown) => setProblem(humanMessage(e)),
      ),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);
  const installing = status?.installing === true;
  useEffect(() => {
    if (!installing) return;
    const timer = setInterval(() => void load(), 3000);
    return () => clearInterval(timer);
  }, [installing, load]);

  const change = async (method: "POST" | "DELETE") => {
    setProblem(null);
    try {
      setStatus(await api<VoiceStatus>("/voice/install", { method }));
      window.dispatchEvent(new Event(VOICE_CHANGED));
    } catch (e) {
      setProblem(humanMessage(e));
    }
  };

  if (!status) return problem ? <Alert>{problem}</Alert> : null;
  return (
    <Card title="XBPM Voice" icon={Mic} collapseKey="settings-voice">
      <p className="text-sm">{status.installed ? t("voice.installed") : installing ? t("voice.installing") : t("voice.offer", { mb: String(status.download_mb) })}</p>
      {(problem || status.error) && <Alert>{problem || status.error}</Alert>}
      <p className="text-xs text-muted">{t("voice.model", { model: status.model })}</p>
      {status.installed ? (
        <Button variant="ghost" onClick={() => setRemoving(true)}>
          {t("voice.remove")}
        </Button>
      ) : (
        <Button disabled={installing} onClick={() => void change("POST")}>
          {t("voice.install")}
        </Button>
      )}
      <ConfirmDialog
        open={removing}
        onOpenChange={setRemoving}
        title={t("voice.remove")}
        message={t("voice.remove_confirm")}
        confirmLabel={t("common.delete")}
        onConfirm={() => {
          setRemoving(false);
          void change("DELETE");
        }}
      />
    </Card>
  );
}
