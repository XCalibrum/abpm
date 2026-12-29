// SPDX-License-Identifier: LicenseRef-ABPM
import { ImageOff } from "lucide-react";
import { useState } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { isFull, type ImageCrop } from "./imageCrop";

/** Publiczny adres zdjęcia z biblioteki (działa bez logowania, także na stronach publicznych). */
export const imageUrl = (id: string, version?: number | string): string => `/api/images/${encodeURIComponent(id)}/file${version ? `?v=${version}` : ""}`;

/**
 * Zdjęcie z biblioteki z kadrem (część oryginału) i szerokością w px (0 = pełna szerokość miejsca).
 * Kadr jest nieniszczący: obraz jest skalowany i przesuwany w kontenerze z `overflow: hidden`.
 */
export function ImageView({ imageId, crop, width = 0, alt = "", version, className, src: given }: { imageId: string; crop?: ImageCrop | null; width?: number; alt?: string; version?: number | string; className?: string; /** inny adres obrazu (strona publiczna, paczka) */ src?: string }) {
  const t = useT();
  const [natural, setNatural] = useState<{ w: number; h: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const style = { width: width > 0 ? width : "100%", maxWidth: "100%" };
  if (!imageId) return null;
  if (failed) {
    return (
      <div role="img" aria-label={alt || t("image.missing")} style={style} className={cn("flex items-center gap-2 rounded-md border border-dashed border-border px-3 py-2 text-xs text-muted", className)}>
        <ImageOff size={14} aria-hidden /> {t("image.missing")}
      </div>
    );
  }
  const src = given ?? imageUrl(imageId, version);
  if (isFull(crop)) return <img src={src} alt={alt} style={style} loading="lazy" onError={() => setFailed(true)} className={cn("block h-auto", className)} />;
  const c = crop as ImageCrop;
  // proporcje kontenera = proporcje kadru w pikselach oryginału; do czasu wczytania obraz jest ukryty
  const ratio = natural ? (c.w * natural.w) / (c.h * natural.h) : undefined;
  return (
    <div style={{ ...style, aspectRatio: ratio }} className={cn("relative overflow-hidden", className)} data-testid="image-crop">
      <img
        src={src}
        alt={alt}
        loading="lazy"
        draggable={false}
        onLoad={(e) => setNatural({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
        onError={() => setFailed(true)}
        style={{ position: "absolute", width: `${100 / c.w}%`, maxWidth: "none", left: `${(-c.x / c.w) * 100}%`, top: `${(-c.y / c.h) * 100}%`, visibility: natural ? "visible" : "hidden" }}
      />
    </div>
  );
}
