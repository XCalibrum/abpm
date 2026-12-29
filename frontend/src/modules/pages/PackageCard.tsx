// SPDX-License-Identifier: LicenseRef-ABPM
/** „Paczka na własny serwer” na ekranie linku publicznego. Korzysta z tego, co jest już zapisane. */
import { Download } from "lucide-react";
import { useState } from "react";
import { Alert, Button, Card, InputField, ProgressIndicator, Segmented } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { buildPackage } from "./packageZip";
import type { Publication } from "./PublicLink";

const trim = (address: string) => address.trim().replace(/\/+$/, "");

const fileName = (name: string) => `${name.replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-+|-+$/g, "") || "strona"}.zip`;

export function PackageCard({ state, name }: { state: Publication; name: string }) {
  const t = useT();
  const direct = window.location.origin;
  const bridge = trim(state.bridge_url ?? "");
  const [address, setAddress] = useState(bridge && state.external ? bridge : direct);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const url = trim(address);
  const problem = !state.enabled
    ? "need_link"
    : state.login_required
      ? "need_guest"
      : !state.origins.length
        ? "need_origin"
        : !/^https?:\/\/[^\s/?#]+(\/[^\s?#]*)?$/i.test(url)
          ? "bad_address"
          : bridge && url === bridge && !state.external
            ? "need_external"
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
        {bridge && <Segmented label={t("pages.package.address")} value={url === bridge ? "bridge" : url === direct ? "direct" : ""} options={[{ value: "bridge", label: t("pages.package.bridge") }, { value: "direct", label: t("pages.package.direct") }]} onChange={(v) => setAddress(v === "bridge" ? bridge : direct)} />}
        <InputField label={t("pages.package.address")} value={address} onChange={setAddress} type="url" />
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
