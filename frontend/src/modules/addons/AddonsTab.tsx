// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, Github, Power, PowerOff, Puzzle, RefreshCw, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, ConfirmDialog, ProgressIndicator } from "@/modules/design_system";
import { ConnectorSettings } from "@/modules/services/ConnectorSettings";
import { useCurrentUser } from "@/modules/shell";
import { humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { AddonSlot } from "./AddonSlot";
import { fetchAddonUpdates, refreshAddons, useAddons, type Addon, type AddonUpdates, type Texts } from "./api";

async function send(path: string, method: string, body?: Blob): Promise<void> {
  // plik idzie surowo (nie JSON), więc poza `api()`
  const res = await fetch(`/api/addons${path}`, { method, body, headers: body ? { "Content-Type": "application/zip" } : undefined });
  if (!res.ok) {
    const data = (await res.json().catch(() => null)) as { error?: { message?: string } } | null;
    throw new Error(data?.error?.message ?? "errors.generic");
  }
}

export function AddonsTab() {
  const t = useT();
  const locale = useLocale();
  const { can } = useCurrentUser();
  const admin = can("server.execute");
  const { installed, disabled, available } = useAddons();
  /** włączone i wyłączone, w stałej kolejności (przełączenie nie przestawia kart) */
  const all = [...installed, ...disabled].sort((a, b) => a.id.localeCompare(b.id));
  /** trwająca operacja: który przycisk i co pokazuje loader */
  const [work, setWork] = useState<{ key: string; step: string } | null>(null);
  const busy = work?.key ?? "";
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Addon | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const [updates, setUpdates] = useState<AddonUpdates>({});
  const [checking, setChecking] = useState(false);
  /** dodatek aktualizowany z pliku, "" = instalacja nowego */
  const target = useRef("");
  const text = (v: Texts) => v[locale] ?? v.en ?? v.pl ?? "";

  useEffect(() => {
    refreshAddons().catch((e: unknown) => setError(humanMessage(e)));
  }, []);

  // po każdej instalacji i usunięciu od nowa; brak odpowiedzi (np. bez Internetu) to nie błąd
  const versions = all.map((a) => `${a.id}@${a.version}`).join();
  useEffect(() => {
    if (!admin || !versions) return;
    let current = true;
    setChecking(true);
    fetchAddonUpdates()
      .then((found) => current && setUpdates(found))
      .catch(() => undefined)
      .finally(() => current && setChecking(false));
    return () => void (current = false);
  }, [admin, versions]);

  const run = async (key: string, step: string, action: () => Promise<void>) => {
    setWork({ key, step });
    setError(null);
    try {
      await action();
      await refreshAddons();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setWork(null);
    }
  };

  const pick = (addonId: string) => {
    target.current = addonId;
    file.current?.click();
  };

  // instalacja nowego z pliku stoi obok „Zainstaluj…”, a gdy nic nie jest zainstalowane ani proponowane, sama
  const upload = admin && (
    <Button busy={busy === "upload"} disabled={!!work} onClick={() => pick("")}>
      <Upload size={14} aria-hidden />
      {t("addons.upload")}
    </Button>
  );

  return (
    <>
      {error && <Alert>{error}</Alert>}
      <ProgressIndicator active={checking} step={t("addons.checking")} />
      {all.map((a) => {
        const update = updates[a.id];
        return (
        <div key={a.id} className="space-y-2">
          <Card
            title={a.name}
            icon={Puzzle}
            collapseKey={`settings-addon-${a.id}`}
            actions={
              admin && (
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="ghost"
                    busy={busy === `switch-${a.id}`}
                    disabled={!!work}
                    onClick={() => {
                      const on = a.enabled === false;
                      void run(`switch-${a.id}`, t(on ? "addons.enabling" : "addons.disabling", { name: a.name }), () => send(`/${a.id}/${on ? "enable" : "disable"}`, "POST"));
                    }}
                  >
                    {a.enabled === false ? <Power size={14} aria-hidden /> : <PowerOff size={14} aria-hidden />}
                    {t(a.enabled === false ? "addons.enable" : "addons.disable")}
                  </Button>
                  {a.catalog !== false && (!update || update.newer) && (
                    <Button variant={update ? "primary" : "ghost"} busy={busy === a.id} disabled={!!work} onClick={() => void run(a.id, t("addons.updating", { name: a.name }), () => send(`/${a.id}/install`, "POST"))}>
                      <RefreshCw size={14} aria-hidden />
                      {update ? t("addons.update_to", { version: update.latest }) : t("addons.update")}
                    </Button>
                  )}
                  <Button variant="ghost" busy={busy === `file-${a.id}`} disabled={!!work} onClick={() => pick(a.id)}>
                    <Upload size={14} aria-hidden />
                    {t("addons.update_file")}
                  </Button>
                  <Button variant="ghost" aria-label={t("addons.remove_named", { name: a.name })} disabled={!!work} onClick={() => setRemoving(a)}>
                    <Trash2 size={14} aria-hidden />
                  </Button>
                </div>
              )
            }
          >
            <p className="text-sm">{text(a.description)}</p>
            <p className="text-xs text-muted">
              {t("addons.version", { version: a.version })}
              {update && !update.newer && `, ${t("addons.current")}`}
            </p>
            {update?.newer && <p className="text-sm font-medium text-accent">{t("addons.newer", { version: update.latest })}</p>}
            {a.enabled === false ? (
              <p className="text-sm text-muted">{t("addons.disabled_text")}</p>
            ) : (
              <>
                <AddonSlot addon={a} part="Settings" />
                {can("settings.manage") && <ConnectorSettings addonId={a.id} />}
              </>
            )}
          </Card>
          <ProgressIndicator active={[a.id, `file-${a.id}`, `switch-${a.id}`].includes(busy)} step={work?.step} />
        </div>
        );
      })}
      {available.map((a, index) => (
        <Card key={a.id} title={a.name} icon={Puzzle} collapseKey={`settings-addon-${a.id}`}>
          <p className="text-sm">{text(a.description)}</p>
          <div className="flex flex-wrap items-center gap-3">
            {admin && (
              <Button variant="primary" busy={busy === a.id} disabled={!!work} onClick={() => void run(a.id, t("addons.installing", { name: a.name }), () => send(`/${a.id}/install`, "POST"))}>
                <Download size={14} aria-hidden />
                {t("addons.install", { name: a.name })}
              </Button>
            )}
            {index === 0 && upload}
            <a
              className="grid h-9 w-9 place-items-center rounded-full border border-border text-muted transition-colors hover:border-accent hover:text-accent"
              href={a.homepage}
              target="_blank"
              rel="noreferrer"
              aria-label={t("addons.homepage")}
              title={t("addons.homepage")}
            >
              <Github size={18} aria-hidden />
            </a>
          </div>
          <ProgressIndicator active={busy === a.id} step={work?.step} />
        </Card>
      ))}
      {!available.length && !all.length && upload && <div>{upload}</div>}
      <ProgressIndicator active={busy === "upload"} step={work?.step} />
      {admin && (
        <input
          ref={file}
          type="file"
          accept=".zip,application/zip"
          className="sr-only"
          tabIndex={-1}
          aria-hidden
          data-testid="addon-file"
          onChange={(e) => {
            const picked = e.target.files?.[0];
            e.target.value = "";
            const id = target.current;
            const name = all.find((x) => x.id === id)?.name;
            const step = name ? t("addons.updating", { name }) : t("addons.installing_file");
            if (picked) void run(id ? `file-${id}` : "upload", step, () => send(id ? `/upload?expected=${id}` : "/upload", "POST", picked));
          }}
        />
      )}
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(o) => !o && setRemoving(null)}
        title={t("addons.remove_named", { name: removing?.name ?? "" })}
        message={t("addons.remove_text")}
        confirmLabel={t("addons.remove")}
        onConfirm={async () => {
          const target = removing;
          setRemoving(null);
          if (target) await run(target.id, t("addons.removing", { name: target.name }), () => send(`/${target.id}`, "DELETE"));
        }}
      />
    </>
  );
}
