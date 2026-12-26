// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";

export interface Editor {
  user_id: string;
  name: string;
  since: string;
}

export const BEAT_MS = 15_000;
/** po tylu ms bez ruchu myszy i klawiatury puls ustaje, więc „edytuje” znika u innych */
export const IDLE_MS = 5 * 60_000;

/**
 * Puls „pracuję nad tym elementem” i lista innych osób, które robią to teraz. `announce` `false`: tylko patrzę,
 * bez zgłaszania siebie. Błędy (brak dostępu) są ciche.
 */
export function usePresence(kind: string, id: string, announce = true): Editor[] {
  const [others, setOthers] = useState<Editor[]>([]);
  useEffect(() => {
    if (!id) return;
    const path = `/presence/${kind}/${id}`;
    let live = true;
    let active = Date.now();
    const touch = () => {
      active = Date.now();
    };
    const beat = () => {
      if (document.visibilityState === "hidden" || Date.now() - active > IDLE_MS) return;
      api<{ others?: Editor[] }>(path, announce ? { method: "PUT" } : {}).then(
        (r) => {
          if (live) setOthers(r?.others ?? []);
        },
        () => undefined,
      );
    };
    window.addEventListener("pointerdown", touch, true);
    window.addEventListener("keydown", touch, true);
    beat();
    const timer = setInterval(beat, BEAT_MS);
    return () => {
      live = false;
      clearInterval(timer);
      window.removeEventListener("pointerdown", touch, true);
      window.removeEventListener("keydown", touch, true);
      setOthers([]);
      if (announce) api(path, { method: "DELETE" }).then(undefined, () => undefined);
    };
  }, [kind, id, announce]);
  return others;
}
