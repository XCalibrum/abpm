// SPDX-License-Identifier: LicenseRef-ABPM
import { Navigate, useParams } from "react-router-dom";
import { AddonSlot } from "./AddonSlot";
import { useAddons } from "./api";

export function AddonPage() {
  const { addonId } = useParams();
  const { installed, disabled } = useAddons();
  const addon = installed.find((a) => a.id === addonId);
  // lista jeszcze się wczytuje albo dodatek usunięto albo wyłączono: Ustawienia pokazują stan
  if (!addon) return installed.length || disabled.length ? <Navigate to="/settings?tab=addons" replace /> : null;
  return <AddonSlot addon={addon} part="Page" />;
}
