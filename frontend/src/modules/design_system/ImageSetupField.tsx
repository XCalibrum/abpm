// SPDX-License-Identifier: LicenseRef-ABPM
import { ImagePlus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { ImageEditor, type ImageSetup } from "./ImageEditor";
import { ImagePicker } from "./ImagePicker";

export interface ImageValue extends ImageSetup {
  image_id: string;
}

/** Ustawienia grafiki w kreatorze: wybór zdjęcia z biblioteki oraz edytor kadru i szerokości. */
export function ImageSetupField({ value, onChange, alt = "" }: { value: ImageValue; onChange: (next: ImageValue) => void; alt?: string }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => setPicking(true)}>
          <ImagePlus size={14} aria-hidden /> {value.image_id ? t("image.change") : t("image.choose")}
        </Button>
        {value.image_id && (
          <Button variant="ghost" onClick={() => onChange({ image_id: "", crop: null, width: 0 })}>
            <Trash2 size={14} aria-hidden /> {t("image.remove")}
          </Button>
        )}
      </div>
      {!value.image_id && <p className="text-sm text-muted">{t("image.not_chosen")}</p>}
      {value.image_id && <ImageEditor key={value.image_id} imageId={value.image_id} value={value} alt={alt} onChange={(next) => onChange({ ...value, ...next })} />}
      {picking && (
        <ImagePicker
          current={value.image_id}
          onClose={() => setPicking(false)}
          onPick={(img) => {
            setPicking(false);
            // inne zdjęcie ma inne proporcje, więc stary kadr przestaje pasować
            onChange(img.id === value.image_id ? value : { image_id: img.id, crop: null, width: value.width });
          }}
        />
      )}
    </div>
  );
}
