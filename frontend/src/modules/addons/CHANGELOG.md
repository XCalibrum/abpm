# addons

## 0.9.0 (2027-01-01)
- Pod ustawieniami dodatku z systemami (np. Analyst) platforma pokazuje ich pomoc AI w zapytaniach i polecenia listy tabel.

## 0.8.0 (2026-12-31)

- `panels.FieldLayout` dla dodatków: układ gotowych pól w sekcjach i kolumnach, tym samym kreatorem co układ rekordu.

## 0.7.1 (2026-12-31)

- Publiczna strona dodatku bierze motyw z ustawień systemu, także gdy gość nie był wcześniej w XBPM.

## 0.7.0 (2026-12-31)
- `window.XBPM.assistant`: dodatek zgłasza czatowi na ekranie listy (`useAssistantList`) i formularze (`useAssistantForm`) tak jak ekrany platformy.

## 0.6.0 (2026-12-31)
- Karta dodatku w Ustawieniach pokazuje, że jest nowsza wersja („Aktualizuj do X”). Przy najnowszej i przy dodatku spoza katalogu nie ma przycisku aktualizacji z GitHuba.

## 0.5.0 (2026-12-29)
- `PublicAddonPage`: publiczna strona dodatku `/public/x/:addonId/:token`.

## Niewydane
- `window.XBPM.panels.AgentActivity`: przebieg agenta tylko do odczytu, na żywo.

## 0.4.0
- `window.XBPM.panels.ProcessInputs`: formularz pól startu procesu, z którego dodatek bierze stałe wartości.

## 0.3.1
- `menu` w `addon.json`: `nested: false` stawia pozycję na tym samym poziomie co sąsiednie, `icon` wybiera ikonę.

## 0.3.0
- `window.XBPM.panels.RunActivity`: przebieg procesu tylko do odczytu, na żywo.
- `ui.ShareButton` przyjmuje rodzaj dodatku `x.<dodatek>.<nazwa>`.

## 0.2.1 — 2026-12-27
- Loader z opisem przy instalacji, aktualizacji i usuwaniu dodatku, widoczny także przy zwiniętej sekcji. W tym czasie pozostałe przyciski czekają.

## 0.2.0 — 2026-12-27
- Dodatek może dać formularz usługi wyzwalającej (`TriggerForm`): jest wtedy rodzajem do wyboru obok webhooka i SOAP, a zapis idzie jego trasą.

## 0.1.2 — 2026-12-27
- Loader, dopóki interfejs dodatku się wczytuje.

## 0.1.1
- „Aktualizuj z pliku” w każdym zainstalowanym dodatku, obok „Aktualizuj”. Osobny przycisk instalacji z pliku jest tylko, gdy jest co zainstalować.

## 0.1.0
- Zakładka Dodatki w Ustawieniach, strony dodatków i ich pozycje w menu.
