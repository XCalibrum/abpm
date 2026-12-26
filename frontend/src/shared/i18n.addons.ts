// SPDX-License-Identifier: LicenseRef-ABPM
/** Teksty dodatków (Ustawienia → Dodatki). PL i EN mają ten sam zestaw kluczy. */

export const ADDONS_PL: Record<string, string> = {
  "addons.tab": "Dodatki",
  "addons.install": "Zainstaluj {name}",
  "addons.update": "Aktualizuj",
  "addons.upload": "Zainstaluj z pliku ZIP",
  "addons.remove": "Usuń dodatek",
  "addons.remove_named": "Usuń dodatek {name}",
  "addons.remove_text": "Razem z dodatkiem znikną dodane przez niego serwery MCP (także ze skilli). Dane dodatku zostaną na serwerze.",
  "addons.version": "Wersja {version}",
  "addons.homepage": "Kod i opis na GitHubie",
  "addons.load_failed": "Nie udało się wczytać dodatku {name}. Odśwież stronę albo zaktualizuj dodatek.",
};

export const ADDONS_EN: Record<string, string> = {
  "addons.tab": "Add-ons",
  "addons.install": "Install {name}",
  "addons.update": "Update",
  "addons.upload": "Install from a ZIP file",
  "addons.remove": "Remove add-on",
  "addons.remove_named": "Remove add-on {name}",
  "addons.remove_text": "The MCP servers added by this add-on will be removed (also from skills). Its data stays on the server.",
  "addons.version": "Version {version}",
  "addons.homepage": "Code and description on GitHub",
  "addons.load_failed": "Could not load the add-on {name}. Reload the page or update the add-on.",
};
