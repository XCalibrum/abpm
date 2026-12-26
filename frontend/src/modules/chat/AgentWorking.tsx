// SPDX-License-Identifier: LicenseRef-ABPM
import { Hourglass } from "lucide-react";
import { createPortal } from "react-dom";
import { LoginOctopus } from "@/modules/shell/LoginOctopus";
import { useT } from "@/shared/i18n";

/** Plakietka „agent pracuje” nad formularzem albo schematem. Unosi się nad treścią, więc niczego nie przesuwa. */
export function AgentWorking({ name }: { name: string }) {
  const t = useT();
  return createPortal(
    <div role="status" className="pointer-events-none fixed bottom-4 left-1/2 z-40 flex w-max max-w-[92vw] -translate-x-1/2 items-center gap-2 rounded-2xl border border-accent/50 bg-surface py-1 pl-2 pr-4 text-sm shadow-glow motion-safe:animate-fade-in lg:left-[calc(50%-13rem)]">
      <LoginOctopus mood="busy" hue={200} className="octo-small h-12 w-16 shrink-0" />
      <Hourglass size={16} aria-hidden className="shrink-0 text-accent motion-safe:animate-spin motion-safe:[animation-duration:2.4s]" />
      <span className="min-w-0 truncate">{t("assistant.working", { name })}</span>
    </div>,
    document.body,
  );
}
