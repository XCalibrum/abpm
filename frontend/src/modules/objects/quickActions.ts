// SPDX-License-Identifier: LicenseRef-ABPM
/** Szybkie akcje obiektu: typy z API `/objects/{id}/quick-actions` i ikony do wyboru (ten sam zestaw co serwer). */
import {
  AlertTriangle,
  Archive,
  Bell,
  Calendar,
  CheckCircle2,
  CreditCard,
  Download,
  FileCheck,
  FileText,
  Flag,
  Mail,
  MessageSquare,
  Package,
  Phone,
  Play,
  Printer,
  RefreshCw,
  Rocket,
  Send,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Star,
  Truck,
  Upload,
  UserPlus,
  Users,
  Wand2,
  XCircle,
  Zap,
  type LucideIcon,
} from "lucide-react";
import type { FilterGroup, PickerSource } from "@/modules/design_system";
import type { ObjectField } from "./ObjectsPage";

export const QUICK_ICONS: Record<string, LucideIcon> = {
  zap: Zap,
  play: Play,
  send: Send,
  mail: Mail,
  phone: Phone,
  "message-square": MessageSquare,
  "file-text": FileText,
  "file-check": FileCheck,
  "check-circle": CheckCircle2,
  "x-circle": XCircle,
  "refresh-cw": RefreshCw,
  calendar: Calendar,
  "user-plus": UserPlus,
  users: Users,
  "shopping-cart": ShoppingCart,
  "credit-card": CreditCard,
  truck: Truck,
  package: Package,
  bell: Bell,
  flag: Flag,
  star: Star,
  rocket: Rocket,
  sparkles: Sparkles,
  wand: Wand2,
  "shield-check": ShieldCheck,
  "alert-triangle": AlertTriangle,
  download: Download,
  upload: Upload,
  printer: Printer,
  archive: Archive,
};

export const quickIcon = (name: string): LucideIcon => QUICK_ICONS[name] ?? Zap;

export type ParamSource = "field" | "value" | "record";

export interface QuickParam {
  key: string;
  source: ParamSource;
  field?: string;
  value?: unknown;
}

export interface QuickAction {
  id: string;
  label: string;
  description: string;
  icon: string;
  process_id: string;
  process_name: string;
  params: QuickParam[];
  visibility: FilterGroup;
  /** uwagi, przez które akcja nie pojawia się w menu rekordu */
  problems: string[];
}

/** Pozycja menu rekordu (tylko akcje, których reguła widoczności pasuje do rekordu). */
export interface QuickMenuItem {
  id: string;
  label: string;
  description: string;
  icon: string;
}

export interface ProcessInput {
  key: string;
  label: string;
  type: string;
  required: boolean;
  object_id: string;
  options: { key: string; label: string }[];
}

export interface ProcessInfo {
  id: string;
  name: string;
  published: boolean;
  inputs: ProcessInput[];
}

interface ProcessItem {
  id: string;
  name: string;
  folder_id?: string | null;
}
export const PROCESS_SOURCE: PickerSource<ProcessItem> = { path: "/processes", folderScope: "processes", toItem: (p) => ({ id: p.id, label: p.name, folder_id: p.folder_id }) };

/** Pola rekordu, które pasują do parametru: dla parametru „Rekord” tylko „Odwołanie” do jego obiektu. */
export const fieldsFor = (input: ProcessInput, fields: ObjectField[]) => (input.type === "record" ? fields.filter((f) => f.type === "reference" && f.ref_object === input.object_id) : fields.filter((f) => f.type !== "file"));

/** Podpowiedź po wyborze procesu: rekord tego obiektu jako „Ten rekord”, pole o tym samym kluczu albo etykiecie jako pole rekordu. */
export function guess(inputs: ProcessInput[], fields: ObjectField[], objectId: string): QuickParam[] {
  const out: QuickParam[] = [];
  for (const input of inputs) {
    if (input.type === "record" && input.object_id === objectId) {
      out.push({ key: input.key, source: "record" });
      continue;
    }
    const label = input.label.trim().toLowerCase();
    const same = fieldsFor(input, fields).find((f) => f.key === input.key || f.label.trim().toLowerCase() === label);
    if (same) out.push({ key: input.key, source: "field", field: same.key });
  }
  return out;
}
