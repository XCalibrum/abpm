// SPDX-License-Identifier: LicenseRef-ABPM
import { ImagePlus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Alert, Button, Card, ImageEditor, ImagePicker, imageUrl, type ImageSetup } from "@/modules/design_system";
import { CompanyLogo } from "@/modules/shell/CompanyLogo";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { setLogo } from "@/shared/look";

/** Najdłuższy bok zapisanego logo w px (dwa razy większy niż największe miejsce, ostre na ekranach HiDPI). */
const MAX_SIDE = 400;

/** Wycina zaznaczony fragment zdjęcia do PNG (przezroczyste tło) albo JPEG (białe tło) o ograniczonym rozmiarze. */
export async function cropToPng(imageId: string, setup: ImageSetup, maxSide = MAX_SIDE, type: "image/png" | "image/jpeg" = "image/png"): Promise<Blob> {
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.src = imageUrl(imageId);
  await img.decode();
  const c = setup.crop ?? { x: 0, y: 0, w: 1, h: 1 };
  const sw = Math.max(1, Math.round(c.w * img.naturalWidth));
  const sh = Math.max(1, Math.round(c.h * img.naturalHeight));
  const scale = Math.min(1, maxSide / Math.max(sw, sh));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(sw * scale));
  canvas.height = Math.max(1, Math.round(sh * scale));
  const context = canvas.getContext("2d");
  if (context && type === "image/jpeg") {
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, canvas.width, canvas.height);
  }
  context?.drawImage(img, c.x * img.naturalWidth, c.y * img.naturalHeight, sw, sh, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("image"))), type, 0.86));
}

/** Logo firmy: wybór zdjęcia, kadr, zapis jako PNG. Pokazuje się na logowaniu, formularzach publicznych i w menu. */
export function LogoCard({ current, onSave, error }: { current: string; onSave: (id: string) => Promise<void> | void; error?: string | null }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  const [source, setSource] = useState("");
  const [setup, setSetup] = useState<ImageSetup>({ crop: null, width: 0 });
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState<string | null>(null);

  const apply = async () => {
    setBusy(true);
    setFail(null);
    try {
      const form = new FormData();
      form.append("file", await cropToPng(source, setup), "logo.png");
      const img = await api<{ id: string }>("/images", { method: "POST", body: form });
      await onSave(img.id);
      setLogo(img.id);
      setSource("");
    } catch (e) {
      setFail(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    await onSave("");
    setLogo("");
  };

  return (
    <Card title={t("settings.logo")} icon={ImagePlus} collapseKey="settings-logo">
      {(fail || error) && <Alert>{fail ?? error}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        {current ? <CompanyLogo height={48} /> : <p className="text-sm text-muted">{t("settings.logo.none")}</p>}
        <Button onClick={() => setPicking(true)}>
          <ImagePlus size={14} aria-hidden /> {t("image.choose")}
        </Button>
        {current && (
          <Button variant="ghost" onClick={() => void remove()}>
            <Trash2 size={14} aria-hidden /> {t("image.remove")}
          </Button>
        )}
      </div>
      <p className="text-xs text-muted">{t("settings.logo.hint")}</p>
      {source && (
        <div className="space-y-3">
          <ImageEditor key={source} imageId={source} value={setup} onChange={setSetup} />
          <Button onClick={() => void apply()} disabled={busy}>
            {t("settings.logo.apply")}
          </Button>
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
    </Card>
  );
}
