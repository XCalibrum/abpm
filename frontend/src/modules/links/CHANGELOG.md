# CHANGELOG — links

## 0.7.0 (2027-01-02)
- Adresy zestawów testów dodatku Tester (`przegladam/zestawy-testow`, `edytuje/zestaw-testow/:suiteId`, przejście zestawu).

## 0.6.0 (2027-01-01)
- Wybrana zakładka jest częścią zdania (`/przegladam/zuzycie/zakladka/uzytkownik`) zamiast `?tab=user`. Stare adresy dalej działają.

## 0.5.1 (2026-12-29)

- Urządzenia strony mają adresy pod usługą „Strona”, zniknął adres ekranu linku w edytorze.

## 0.5.0 (2026-12-29)
- Urządzenia strony (`config/pages/:pageId/devices…`) mają adresy zdaniami. Kiosk `kiosk/:kid` i `kiosk/:kid/:pageId` nie jest tłumaczony, bo musi zostać w zakresie zainstalowanej aplikacji.

## 0.4.0 (2026-12-29)
- Adres linku publicznego strony (`config/pages/:pageId/public`) i trasy gości `public/page/:token`, które nie są tłumaczone.

## 0.3.0 (2026-12-29)
- Adres uruchomienia procesu ze strony (`pages/:pageId/run/:componentId`).

## 0.2.0 (2026-12-28)
- Adres podwidoku kompilatora.

## 0.1.3 — 2026-12-27
- Zdania dla pilotów: przegladam/piloty, dodaje/pilota, uzywam/pilota, edytuje/pilota.
- Zdania dla ekranów dodatków (lista, nowy, element, widok elementu) zamiast surowego `/addons/...`.

## 0.1.2 — 2026-12-27
- Zdanie dla ustawień punktu kontrolnego (`processes/:processId/checkpoints/:checkpointId`).

## 0.1.1 — 2026-12-27
- Zdanie dla podczatu zlecenia (`agents/:agentId/chat/:conversationId/sub/:runId`).

## 0.1.0 — 2026-12-26
- Adresy stron jako zdania po polsku i po angielsku, nazwa elementu i skrót identyfikatora, stare adresy dalej działają.
