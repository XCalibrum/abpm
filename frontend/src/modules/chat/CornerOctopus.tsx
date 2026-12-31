// SPDX-License-Identifier: LicenseRef-ABPM
import { Hourglass } from "lucide-react";
import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { cn } from "@/shared/cn";
import { useOctopusHidden } from "@/shared/octopusChoice";
import { ClipOctopus } from "./ClipOctopus";

/** Ośmiornica w prawym dolnym rogu: otwiera czat z agentem, a gdy agent pracuje, mówi o tym w dymku jak z Windows 95.
 *  Ukrytą w „Moich ustawieniach” pokazujemy tylko na czas pracy agenta. Ctrl+. (na Macu Cmd+.) otwiera czat zawsze. */
export function CornerOctopus({ working, hint, busyText, onOpen, screen }: { working: boolean; hint: string; busyText: string; onOpen: () => void; screen?: boolean }) {
  const hidden = useOctopusHidden();
  const open = useRef(onOpen);
  open.current = onOpen;
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (e.key !== "." || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.repeat || e.defaultPrevented) return;
      e.preventDefault();
      open.current();
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, []);
  if (hidden && !working) return null;
  return createPortal(
    <button type="button" aria-label={hint} onClick={onOpen} data-screen-octopus={screen || undefined} className="save-octo-in group fixed bottom-3 right-3 z-40 flex items-end gap-3 rounded-2xl">
      <span className={cn("clip-balloon mb-14", !working && "hidden group-hover:block group-focus-visible:block")}>
        {working && <Hourglass size={14} aria-hidden className="mr-1.5 inline align-[-2px] motion-safe:animate-spin motion-safe:[animation-duration:2.4s]" />}
        {working ? busyText : hint}
      </span>
      <ClipOctopus busy={working} className="pointer-events-none h-28 w-[4.5rem] shrink-0" />
    </button>,
    document.body,
  );
}
