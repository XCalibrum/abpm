// SPDX-License-Identifier: LicenseRef-ABPM
import { QrCode } from "lucide-react";
import { useMemo, useState } from "react";
import { encode } from "uqr";
import { Button } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

/** Adres, który aplikacja w telefonie ma poznać z kodu: ten, pod którym osoba otworzyła XBPM. */
export function serverAddress(): string {
  return window.location.origin;
}

/** Kod QR z adresem XBPM: aplikacja XBPM Mobile czyta go zamiast wpisywania adresu. */
export function ServerQr() {
  const t = useT();
  const [open, setOpen] = useState(false);
  const address = serverAddress();
  const matrix = useMemo(() => (open ? encode(address, { ecc: "M", border: 2 }).data : null), [open, address]);

  return (
    <div className="mt-3 border-t border-border pt-3">
      <Button variant="secondary" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        <QrCode size={14} aria-hidden />
        {open ? t("ext.qr.hide") : t("ext.qr.show")}
      </Button>
      {matrix && (
        <div className="mt-3 flex flex-wrap items-center gap-4">
          {/* biały podkład zostaje też w ciemnym motywie, bo czytnik potrzebuje ciemnych modułów na jasnym tle */}
          <svg
            role="img"
            aria-label={t("ext.qr.label", { address })}
            viewBox={`0 0 ${matrix.length} ${matrix.length}`}
            className="h-44 w-44 rounded-md bg-white"
            shapeRendering="crispEdges"
          >
            {matrix.flatMap((row, y) => row.map((on, x) => (on ? <rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} fill="#000" /> : null)))}
          </svg>
          <div className="min-w-0 max-w-sm text-sm">
            <p className="text-muted">{t("ext.qr.how")}</p>
            <p className="mt-1 break-all font-mono text-xs">{address}</p>
          </div>
        </div>
      )}
    </div>
  );
}
