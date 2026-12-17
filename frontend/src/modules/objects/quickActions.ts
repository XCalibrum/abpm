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
import type { FilterGroup } from "@/modules/design_system";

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
