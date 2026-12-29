// SPDX-License-Identifier: LicenseRef-ABPM
/** „Paczka na własny serwer” w usłudze „Strona”. Korzysta z tego, co jest już zapisane. */
import { Download } from "lucide-react";
import { useState } from "react";
import { Alert, Button, Card, ProgressIndicator } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { buildPackage } from "./packageZip";
import type { Publication } from "./PublicLink";

const trim = (address: string) => address.trim().replace(/\/+$/, "");

const fileName = (name: string) => `${name.replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-+|-+$/g, "") || "strona"}.zip`;

export function PackageCard({ state, name }: { state: Publication; name: string }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // bez wybierania: adres wskazuje serwer (most albo Ustawienia), a bez niego ten z przeglądarki
  const url = trim(state.package_address || window.location.origin);
  const problem = !state.enabled
    ? "need_link"
    : state.login_required
      ? "need_guest"
      : !state.origins.length
        ? "need_origin"
        : url.startsWith("http:") && state.origins.some((o) => o.startsWith("https:"))
          ? "mixed"
          : null;

  const download = async () => {
    setBusy(true);
    setError(null);
    try {
      const token = state.path?.split("/").pop() ?? "";
      const blob = await buildPackage({ address: url, token, name }, state.origins);
      if (!blob) {
        setError(t("pages.package.missing"));
        return;
      }
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = fileName(name);
      link.click();
      URL.revokeObjectURL(link.href);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title={t("pages.package.title")} info={t("pages.package.info")} collapseKey="page.public.package">
      <div className="space-y-3">
        <p className="break-all text-sm text-muted">{t("pages.package.address", { address: url })}</p>
        {problem && <p className="text-sm text-muted">{t(`pages.package.${problem}`)}</p>}
        {error && <Alert>{error}</Alert>}
        {busy ? (
          <ProgressIndicator active step={t("pages.package.building")} />
        ) : (
          <Button disabled={!!problem} onClick={() => void download()}>
            <Download size={14} aria-hidden />
            {t("pages.package.download")}
          </Button>
        )}
      </div>
    </Card>
  );
}
