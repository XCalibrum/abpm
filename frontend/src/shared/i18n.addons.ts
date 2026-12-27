// SPDX-License-Identifier: LicenseRef-ABPM
/** Teksty dodatków (Ustawienia → Dodatki). PL i EN mają ten sam zestaw kluczy. */

export const ADDONS_PL: Record<string, string> = {
  "addons.tab": "Dodatki",
  "perm.remote.view": "Piloty: podgląd i naciskanie",
  "perm.remote.manage": "Piloty: tworzenie i zmiany",
  "addons.install": "Zainstaluj {name}",
  "addons.update": "Aktualizuj",
  "addons.updating": "Aktualizuję dodatek {name}. To może potrwać kilka minut.",
  "addons.installing": "Instaluję dodatek {name}. To może potrwać kilka minut.",
  "addons.installing_file": "Instaluję dodatek z pliku. To może potrwać kilka minut.",
  "addons.removing": "Usuwam dodatek {name}.",
  "addons.update_file": "Aktualizuj z pliku",
  "addons.upload": "Zainstaluj z pliku ZIP",
  "addons.remove": "Usuń dodatek",
  "addons.remove_named": "Usuń dodatek {name}",
  "addons.remove_text": "Dodatek przestanie działać, a to, co dodał do XBPM (np. serwery MCP, także ze skilli), zniknie. Dane dodatku zostaną na serwerze.",
  "addons.version": "Wersja {version}",
  "addons.homepage": "Kod i opis na GitHubie",
  "addons.load_failed": "Nie udało się wczytać dodatku {name}. Odśwież stronę albo zaktualizuj dodatek.",
};

export const ADDONS_EN: Record<string, string> = {
  "addons.tab": "Add-ons",
  "perm.remote.view": "Remotes: view and press",
  "perm.remote.manage": "Remotes: create and change",
  "addons.install": "Install {name}",
  "addons.update": "Update",
  "addons.updating": "Updating the add-on {name}. This can take a few minutes.",
  "addons.installing": "Installing the add-on {name}. This can take a few minutes.",
  "addons.installing_file": "Installing the add-on from a file. This can take a few minutes.",
  "addons.removing": "Removing the add-on {name}.",
  "addons.update_file": "Update from a file",
  "addons.upload": "Install from a ZIP file",
  "addons.remove": "Remove add-on",
  "addons.remove_named": "Remove add-on {name}",
  "addons.remove_text": "The add-on stops working and what it added to XBPM (e.g. MCP servers, also in skills) is removed. Its data stays on the server.",
  "addons.version": "Version {version}",
  "addons.homepage": "Code and description on GitHub",
  "addons.load_failed": "Could not load the add-on {name}. Reload the page or update the add-on.",
};
