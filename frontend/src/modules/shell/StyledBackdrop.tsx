// SPDX-License-Identifier: LicenseRef-ABPM
import { AntarcticScene } from "@/shared/Antarctic";
import { DroneBattle } from "@/shared/drones";
import { EgyptScene } from "@/shared/Egypt";
import { useLook } from "@/shared/look";
import { NeuralOctopus } from "@/shared/NeuralOctopus";
import { OceanBackdrop } from "./OceanBackdrop";

/**
 * Tło ekranów poza aplikacją (hasło, zgoda aplikacji, formularz publiczny, przerwa techniczna) według stylu
 * graficznego: morze, sieć neuronowa, obrona powietrzna, Antarktyda z pingwinami albo Egipt. Rodzic musi mieć `relative` (albo `fixed`).
 */
export function StyledBackdrop({ dusk = false, error = false }: { dusk?: boolean; error?: boolean }) {
  const look = useLook();
  if (look === "sea") return <OceanBackdrop dusk={dusk} ships={false} />;
  if (look === "penguins") return <AntarcticScene className="!absolute inset-0" />;
  if (look === "egypt") return <EgyptScene className="!absolute inset-0" />;
  if (look === "drones") return <DroneBattle className="pointer-events-none absolute inset-0" />;
  return (
    <div aria-hidden data-testid="neuro-backdrop" className="pointer-events-none absolute inset-0 overflow-hidden">
      <span className="lc-blob -left-24 -top-24 h-96 w-96 bg-accent" />
      <span className="lc-blob -bottom-32 right-0 h-[28rem] w-[28rem] bg-accent" style={{ animationDelay: "-6s", opacity: 0.3 }} />
      <NeuralOctopus className="absolute inset-0 h-full w-full opacity-70" energy={error ? 0.16 : 0.22} tone={error ? "hit" : "normal"} />
    </div>
  );
}
