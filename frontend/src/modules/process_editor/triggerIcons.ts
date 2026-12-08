// SPDX-License-Identifier: LicenseRef-ABPM
import { MessageSquare, Workflow, Zap, type LucideIcon } from "lucide-react";
import type { TriggerKind } from "./processApi";

/** Ikony wyzwalaczy procesu — na bloczku startowym i w jego ustawieniach. */
export const TRIGGER_ICONS: Record<TriggerKind, LucideIcon> = { manual: MessageSquare, event: Zap, process: Workflow };
