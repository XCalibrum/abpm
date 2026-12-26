// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Interfejs dla dodatków. Dodatek nie pakuje własnego Reacta: przy budowaniu mapuje `react`, `react/jsx-runtime`,
 * `react-router-dom` i `@xbpm/sdk` na `window.XBPM`. Zmiana niezgodna = wyższe `API_VERSION` (backend).
 */
import * as React from "react";
import * as dom from "react-dom";
import * as jsx from "react/jsx-runtime";
import * as router from "react-router-dom";
import * as ui from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, ApiError, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { t, useLocale } from "@/shared/i18n";
import { refreshAddons } from "./api";

export interface AddonModule {
  Page?: React.ComponentType;
  Settings?: React.ComponentType;
  /** nakładka na każdym ekranie (dodatek z `layer` w addon.json) */
  Layer?: React.ComponentType;
}

const sdk = { React, jsx, dom, router, ui, api, ApiError, humanMessage, cn, t, useLocale, useCurrentUser, refreshAddons };

const loaded = new Map<string, Promise<AddonModule>>();

let importer = (url: string): Promise<AddonModule> => import(/* @vite-ignore */ url) as Promise<AddonModule>;

/** Tylko dla testów: podmiana ładowania modułu. */
export function setAddonImporter(next: (url: string) => Promise<AddonModule>): void {
  importer = next;
  loaded.clear();
}

export function loadAddon(url: string): Promise<AddonModule> {
  (window as unknown as { XBPM?: typeof sdk }).XBPM = sdk;
  let module = loaded.get(url);
  if (!module) {
    module = importer(url);
    // nieudane pobranie można powtórzyć
    module.catch(() => loaded.delete(url));
    loaded.set(url, module);
  }
  return module;
}
