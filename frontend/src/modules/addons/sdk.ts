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
import { GuestsPanel } from "@/modules/guests/GuestsPanel";
import { api, ApiError, humanMessage } from "@/shared/api";
import { choiceField, flagField, textField, useAssistantForm } from "@/shared/assistantForm";
import { letterParam, pageParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { cn } from "@/shared/cn";
import { t, useLocale } from "@/shared/i18n";
import { refreshAddons } from "./api";
import { FieldLayout } from "./FieldLayout";
import { ProcessInputs } from "./ProcessInputs";
import { AgentActivity, RunActivity } from "./RunActivity";

/** Co dodatek chce wysłać przy zapisie usługi wyzwalającej: platforma dokłada nazwę i nazwę zdarzenia. */
export interface TriggerDraft {
  /** trasa dodatku: `POST url` tworzy (odpowiedź `{id}`), `PUT url/{id}` zmienia */
  url: string;
  body: Record<string, unknown>;
  /** np. z propozycji AI: platforma wpisuje je w puste pola formularza */
  suggested?: { name: string; event_name: string } | null;
}

export interface TriggerFormProps {
  /** zmieniana usługa; brak przy nowej */
  serviceId?: string;
  /** `null`, dopóki wybór jest niepełny */
  onChange: (draft: TriggerDraft | null) => void;
}

export interface AddonModule {
  Page?: React.ComponentType;
  Settings?: React.ComponentType;
  /** nakładka na każdym ekranie (dodatek z `layer` w addon.json) */
  Layer?: React.ComponentType;
  /** część formularza usługi wyzwalającej (dodatek z `triggers` w addon.json) */
  TriggerForm?: React.ComponentType<TriggerFormProps>;
}

/** Gotowe widoki platformy dla dodatków. */
const panels = { RunActivity, AgentActivity, ProcessInputs, Guests: GuestsPanel, FieldLayout };

/** Ekran dodatku zgłasza czatowi listę (`useAssistantList`) albo formularz (`useAssistantForm`), tak jak ekrany
 *  platformy. Bez zgłoszenia agent zna tylko adres i tytuł. Treść ekranów dodatków liczy się jako obca. */
const assistant = { useAssistantList, useAssistantForm, searchParam, letterParam, pageParams, textField, flagField, choiceField };

const sdk = { assistant, panels, React, jsx, dom, router, ui, api, ApiError, humanMessage, cn, t, useLocale, useCurrentUser, refreshAddons };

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
