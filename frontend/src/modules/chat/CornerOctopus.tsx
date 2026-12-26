// SPDX-License-Identifier: LicenseRef-ABPM
import { Hourglass } from "lucide-react";
import { createPortal } from "react-dom";
import { LoginOctopus } from "@/modules/shell/LoginOctopus";
import { cn } from "@/shared/cn";

/** Ośmiornica w prawym dolnym rogu: otwiera czat z agentem, a gdy agent pracuje, mówi o tym w dymku. */
export function CornerOctopus({ working, hint, busyText, onOpen }: { working: boolean; hint: string; busyText: string; onOpen: () => void }) {
  return createPortal(
    <button type="button" aria-label={hint} onClick={onOpen} className="save-octo-in group fixed bottom-3 right-3 z-40 flex items-end gap-1 rounded-2xl">
      <span className={cn("mb-4 rounded-2xl border border-accent/50 bg-surface px-3 py-1.5 text-sm shadow-md", !working && "hidden group-hover:block group-focus-visible:block")}>
        {working && <Hourglass size={14} aria-hidden className="mr-1.5 inline align-[-2px] text-accent motion-safe:animate-spin motion-safe:[animation-duration:2.4s]" />}
        {working ? busyText : hint}
      </span>
      <LoginOctopus mood={working ? "busy" : "happy"} hue={200} className="octo-small pointer-events-none h-16 w-24 shrink-0 [&_.login-octo-clickable]:pointer-events-none" />
    </button>,
    document.body,
  );
}
