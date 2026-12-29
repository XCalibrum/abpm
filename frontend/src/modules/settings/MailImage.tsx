// SPDX-License-Identifier: LicenseRef-ABPM
import { ImagePlus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Alert, Button, ImageEditor, ImagePicker, imageUrl, ProgressIndicator, type ImageSetup } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { cropToPng } from "./LogoCard";

/** Grafika wiadomości: wybór zdjęcia, kadr i zapis mniejszej kopii w formacie, który pokaże każda poczta. */
export function MailImage({ label, shown, empty, removeLabel, maxSide, type, onSave }: { label: string; /** id pokazywanego zdjęcia */ shown: string; empty: string; /** przycisk usunięcia, puste = nie ma czego usuwać */ removeLabel: string; maxSide: number; type: "image/png" | "image/jpeg"; onSave: (id: string) => Promise<void> }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  const [source, setSource] = useState("");
  const [setup, setSetup] = useState<ImageSetup>({ crop: null, width: 0 });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const apply = async () => {
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", await cropToPng(source, setup, maxSide, type), type === "image/png" ? "mail.png" : "mail.jpg");
      const made = await api<{ id: string }>("/images", { method: "POST", body: form });
      await onSave(made.id);
      setSource("");
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div role="group" aria-label={label} className="flex flex-col gap-2">
      <span className="text-sm text-muted">{label}</span>
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        {shown ? <img src={imageUrl(shown)} alt="" className="max-h-16 max-w-full rounded border border-border bg-white object-contain p-1" /> : <span className="text-sm text-muted">{empty}</span>}
        <Button aria-label={`${t("image.choose")}: ${label}`} onClick={() => setPicking(true)}>
          <ImagePlus size={14} aria-hidden /> {t("image.choose")}
        </Button>
        {removeLabel && (
          <Button variant="ghost" onClick={() => void onSave("")}>
            <Trash2 size={14} aria-hidden /> {removeLabel}
          </Button>
        )}
      </div>
      {source && (
        <div className="space-y-3">
          <ImageEditor key={source} imageId={source} value={setup} onChange={setSetup} />
          <Button onClick={() => void apply()} busy={busy}>
            {t("maildesign.image.apply")}
          </Button>
          <ProgressIndicator active={busy} />
        </div>
      )}
      {picking && (
        <ImagePicker
          onClose={() => setPicking(false)}
          onPick={(img) => {
            setPicking(false);
            setSetup({ crop: null, width: 0 });
            setSource(img.id);
          }}
        />
      )}
    </div>
  );
}
