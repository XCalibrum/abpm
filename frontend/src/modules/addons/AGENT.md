# F42 — addons (dodatki, UI)

Host interfejsu dodatków. Dodatek to moduł ES z opcjonalnymi eksportami `Page`, `Settings`, `TriggerForm` (usługi wyzwalające) i `Layer` (nakładka, `AddonLayers.tsx`), ładowany z
`/api/addons/<id>/web/index.js`. Korzysta z `window.XBPM` (`sdk.ts`). Teksty dodatek ma własne (PL i EN). Wybór z dużych zbiorów: `ui.PickerDialog` / `ui.PickerField`, przebieg procesu do podglądu:
`panels.RunActivity` (przebieg procesu), `panels.AgentActivity` (przebieg agenta), udostępnianie własnych elementów: `ui.ShareButton kind="x.<id>.<nazwa>"`.
