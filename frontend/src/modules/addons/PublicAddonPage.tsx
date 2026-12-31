// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, ProgressIndicator } from "@/modules/design_system";
import { apiUrl } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { useLook } from "@/shared/look";
import { loadPublic } from "./publicLoader";

/** Publiczna strona dodatku (`/public/x/:addonId/:token`), bez logowania. Cały wygląd robi `web/public.js` dodatku. */
export function PublicAddonPage() {
  const { addonId = "", token = "" } = useParams();
  const t = useT();
  const locale = useLocale();
  // motyw z ustawień systemu także dla gościa bez logowania (jak na stronie formularza)
  useLook();
  const box = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");

  useEffect(() => {
    let current = true;
    let cleanup: (() => void) | void;
    // osobny element na każde uruchomienie, żeby poprzednie nie pisało po nowym
    const host = document.createElement("div");
    box.current?.replaceChildren(host);
    setState("loading");
    const base = apiUrl(`/public-x/${encodeURIComponent(addonId)}`);
    loadPublic(`${base}/public.js`)
      .then(async (m) => {
        if (!current) return;
        const done = await m.mount(host, { api: `${base}/${encodeURIComponent(token)}`, token, locale });
        if (!current) return done?.();
        cleanup = done;
        setState("ready");
      })
      .catch(() => current && setState("failed"));
    return () => {
      current = false;
      cleanup?.();
      host.remove();
    };
  }, [addonId, token, locale]);

  return (
    <main className="mx-auto max-w-2xl p-4">
      {state === "failed" && <Alert>{t("addons.public.missing")}</Alert>}
      <ProgressIndicator active={state === "loading"} />
      <div ref={box} />
    </main>
  );
}
