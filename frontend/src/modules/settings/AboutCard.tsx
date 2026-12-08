// SPDX-License-Identifier: LicenseRef-ABPM
import { Info } from "lucide-react";
import { useEffect, useState } from "react";
import { Card } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface About {
  version: string;
  licensor: string;
  noncommercial: string;
  commercial_price_eur_year: number;
  portal_url: string;
}

/** „O programie”: wersja, właściciel praw i warunki licencji. Informacja, bez blokowania funkcji. */
export function AboutCard() {
  const t = useT();
  const [about, setAbout] = useState<About | null>(null);
  useEffect(() => {
    api<About>("/about").then(setAbout, () => setAbout(null));
  }, []);
  if (!about) return null;
  return (
    <Card title={t("settings.about")} icon={Info}>
      <p className="text-sm">{t("settings.about.version", { version: about.version, licensor: about.licensor })}</p>
      <p className="text-sm text-muted">{t("settings.about.free", { license: about.noncommercial })}</p>
      <p className="text-sm text-muted">{t("settings.about.commercial", { price: about.commercial_price_eur_year })}</p>
      {about.portal_url && (
        <a className="link text-sm" href={about.portal_url} target="_blank" rel="noreferrer">
          {t("settings.about.portal")}
        </a>
      )}
    </Card>
  );
}
