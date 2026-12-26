// SPDX-License-Identifier: LicenseRef-ABPM
import { AddonSlot } from "./AddonSlot";
import { useAddons } from "./api";

/** Nakładki dodatków (np. mikrofon dyktowania), widoczne na każdym ekranie. */
export function AddonLayers() {
  const { installed } = useAddons();
  return (
    <>
      {installed
        .filter((a) => a.layer)
        .map((a) => (
          <AddonSlot key={a.id} addon={a} part="Layer" />
        ))}
    </>
  );
}
