// SPDX-License-Identifier: LicenseRef-ABPM
/** Podgląd szkicu na telefonie i komputerze. Treść siedzi w osobnej ramce o szerokości urządzenia (portal Reacta),
 *  więc układy zależne od szerokości ekranu zachowują się jak naprawdę. Dane z obiektów są przykładowe. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Segmented } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { isSite, type Component } from "./pagesApi";
import { PageBody } from "./PageView";
import { StyledFrame, usePreviewCss } from "./PageStyle";
import { PREVIEW } from "./StylePreview";

const SIZES = { computer: { width: 1280, height: 800 }, phone: { width: 390, height: 760 } };
type Device = keyof typeof SIZES;

function DeviceFrame({ device, title, children }: { device: Device; title: string; children: ReactNode }) {
  const [body, setBody] = useState<HTMLElement | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState(0);
  const { width, height } = SIZES[device];
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setRoom(el.clientWidth);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  const scale = room && room < width ? room / width : 1;
  return (
    <div ref={box} className="min-w-0 overflow-hidden">
      <div className="mx-auto overflow-hidden rounded-xl border-4 border-border" style={{ width: width * scale + 8, height: height * scale + 8 }}>
        <iframe
          title={title}
          srcDoc="<!doctype html><html><head></head><body></body></html>"
          style={{ width, height, border: 0, transform: `scale(${scale})`, transformOrigin: "0 0" }}
          onLoad={(e) => {
            const doc = e.currentTarget.contentDocument;
            if (!doc) return;
            for (const node of document.querySelectorAll('style, link[rel="stylesheet"]')) doc.head.appendChild(doc.importNode(node, true));
            doc.documentElement.className = document.documentElement.className;
            doc.body.className = "bg-bg text-text";
            setBody(doc.body);
          }}
        />
      </div>
      {body &&
        createPortal(
          // podgląd się ogląda: linki stron i adresów nie wyprowadzają z edytora
          <div
            onClickCapture={(e) => {
              const link = (e.target as Element).closest("a");
              if (link && !link.getAttribute("href")?.startsWith("#")) {
                e.preventDefault();
                e.stopPropagation();
              }
            }}
          >
            {children}
          </div>,
          body,
        )}
    </div>
  );
}

export function DevicePreview({ components, pageId, parentId }: { components: Component[]; pageId?: string; parentId: string }) {
  const t = useT();
  const [device, setDevice] = useState<Device>("computer");
  const style = components.find((c) => c.type === "style");
  const css = usePreviewCss(style?.css ?? "", style?.style_inherit ?? true, parentId, pageId);
  const site = isSite(components);
  return (
    <div className="space-y-3">
      <Segmented<Device> label={t("pages.site.device")} value={device} onChange={setDevice} options={(["computer", "phone"] as Device[]).map((d) => ({ value: d, label: t(`pages.site.device.${d}`) }))} />
      <DeviceFrame key={device} device={device} title={t("pages.site.preview")}>
        <div className={site ? undefined : "p-3"}>
          <StyledFrame scope="preview" css={css} flush={site}>
            <PageBody components={components} pageId="preview" {...PREVIEW} />
          </StyledFrame>
        </div>
      </DeviceFrame>
    </div>
  );
}
