// SPDX-License-Identifier: LicenseRef-ABPM
import { FileUp, History, Trash2, X } from "lucide-react";
import { useState } from "react";
import { AutoSaveStatus, Button, Card, Segmented, TextArea, useAutoSave } from "@/modules/design_system";
import { PathTree } from "@/modules/forms";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

export interface SampleFile {
  name: string;
  content_type: string;
  size: number;
}
export type TriggerSampleValue = { kind: "json"; json: unknown } | { kind: "file"; file: SampleFile } | { kind: "files"; files: SampleFile[] };

/** Ładunek, jaki da żądanie (jak `sample_payload` w A19): pliki jako `{"$file": …}` pod `file` albo `files`. */
export function samplePayload(sample: TriggerSampleValue | null | undefined): unknown {
  if (!sample) return null;
  const ref = (f: SampleFile) => ({ $file: { id: "", ...f } });
  if (sample.kind === "json") return Array.isArray(sample.json) ? { value: sample.json } : sample.json;
  if (sample.kind === "file") return { file: ref(sample.file) };
  return { files: sample.files.map(ref) };
}

const fileOf = (f: File): SampleFile => ({ name: f.name, content_type: f.type || "application/octet-stream", size: f.size });

/**
 * „Przykładowe żądanie” usługi wyzwalającej: treść JSON (wklejona), jeden plik albo lista plików (nazwa, typ, rozmiar
 * z wybranych plików, bez wysyłania treści). Webhook może zapamiętać ostatnie żądanie. Pod spodem drzewo pól, które
 * proces dostanie jako dane startu.
 */
export function TriggerSample({ serviceId, webhook, initial, onSaved }: { serviceId: string; webhook: boolean; initial: TriggerSampleValue | null; onSaved: (s: TriggerSampleValue | null) => void }) {
  const t = useT();
  const [kind, setKind] = useState<TriggerSampleValue["kind"]>(initial?.kind ?? "json");
  const [text, setText] = useState(initial?.kind === "json" ? JSON.stringify(initial.json, null, 2) : "");
  const [files, setFiles] = useState<SampleFile[]>(initial?.kind === "file" ? [initial.file] : initial?.kind === "files" ? initial.files : []);
  const [saved, setSaved] = useState<TriggerSampleValue | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  let parsed: unknown = undefined;
  let jsonError = "";
  if (kind === "json" && text.trim()) {
    try {
      parsed = JSON.parse(text) as unknown;
      if (typeof parsed !== "object" || parsed === null) jsonError = t("trigger.sample.json_object");
    } catch {
      jsonError = t("trigger.sample.json_invalid");
    }
  }
  const draft: TriggerSampleValue | null = kind === "json" ? (parsed !== undefined && !jsonError ? { kind, json: parsed } : null) : files.length === 0 ? null : kind === "file" ? { kind, file: files[0]! } : { kind, files };

  /** `show` = treść przyszła z serwera (ostatnie żądanie, wyczyszczenie) i ma się pokazać w polach */
  const send = async (path: string, body?: unknown, show = true) => {
    setBusy(true);
    setError(null);
    try {
      const svc = await api<{ config: { sample?: TriggerSampleValue } }>(path, body === undefined ? { method: "POST" } : { method: "PUT", body });
      const next = svc.config.sample ?? null;
      setSaved(next);
      onSaved(next);
      if (show) {
        const json = next?.kind === "json" ? JSON.stringify(next.json, null, 2) : "";
        const nextFiles = next?.kind === "file" ? [next.file] : next?.kind === "files" ? next.files : [];
        const nextKind = next?.kind ?? kind;
        setKind(nextKind);
        setText(json);
        setFiles(nextFiles);
        auto.accept([nextKind, json, nextFiles]);
      }
      return true;
    } catch (e) {
      setError(humanMessage(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const sample = `/trigger-services/${serviceId}/sample`;
  // pusty albo błędny przykład niczego nie nadpisuje (błąd widać przy polu)
  const auto = useAutoSave([kind, text, files], () => (draft ? send(sample, { sample: draft }, false) : true));

  return (
    <Card title={t("trigger.sample")} collapseKey="trigger.sample" summary={saved ? t(`trigger.sample.kind.${saved.kind}`) : t("trigger.sample.none")}>
      <div className="space-y-3">
        <Segmented label={t("trigger.sample.kind")} value={kind} onChange={setKind} options={(["json", "file", "files"] as const).map((k) => ({ value: k, label: t(`trigger.sample.kind.${k}`) }))} />
        {kind === "json" ? (
          // treść JSON — natywne pole `mono` (zawija, bez WYSIWYG)
          <TextArea mono label={t("trigger.sample.json")} value={text} onChange={setText} rows={8} error={jsonError || undefined} />
        ) : (
          <div className="space-y-2">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-field px-3 py-1.5 text-sm hover:border-accent hover:text-accent">
              <FileUp size={14} aria-hidden />
              {t(kind === "file" ? "trigger.sample.pick_file" : "trigger.sample.pick_files")}
              <input
                type="file"
                multiple={kind === "files"}
                className="sr-only"
                aria-label={t(kind === "file" ? "trigger.sample.pick_file" : "trigger.sample.pick_files")}
                onChange={(e) => {
                  const picked = Array.from(e.target.files ?? []).map(fileOf);
                  setFiles(kind === "file" ? picked.slice(0, 1) : [...files, ...picked].slice(0, 20));
                  e.target.value = "";
                }}
              />
            </label>
            {files.length > 0 && (
              <ul aria-label={t("trigger.sample.files")} className="divide-y divide-border rounded-md border border-border">
                {files.map((f, i) => (
                  <li key={`${f.name}-${i}`} className="flex items-center gap-2 px-2 py-1.5 text-sm">
                    <span className="min-w-0 flex-1 truncate">{f.name}</span>
                    <span className="shrink-0 text-xs text-muted">
                      {f.content_type} · {t("trigger.sample.size", { kb: Math.max(1, Math.round(f.size / 1024)) })}
                    </span>
                    <button type="button" aria-label={t("trigger.sample.remove_file", { name: f.name })} onClick={() => setFiles(files.filter((_, j) => j !== i))} className="grid h-6 w-6 place-items-center rounded text-muted hover:text-danger">
                      <X size={13} aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <div className="flex flex-wrap gap-2">
          <AutoSaveStatus state={auto.state} onRetry={() => void auto.flush()} />
          {webhook && (
            <Button busy={busy} onClick={() => void send(`${sample}/from-last`)}>
              <History size={14} aria-hidden />
              {t("trigger.sample.from_last")}
            </Button>
          )}
          {saved && (
            <Button variant="ghost" busy={busy} onClick={() => void send(sample, { sample: null })}>
              <Trash2 size={14} aria-hidden />
              {t("trigger.sample.clear")}
            </Button>
          )}
        </div>
        {saved && (
          <section aria-label={t("trigger.sample.fields")} className="space-y-1">
            <p className="text-xs font-medium text-muted">{t("trigger.sample.fields")}</p>
            <PathTree label={t("trigger.sample.fields")} sample={samplePayload(saved)} picked="" onPick={() => undefined} />
          </section>
        )}
      </div>
    </Card>
  );
}
