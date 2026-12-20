# A24: transfer (eksport i import)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (wzór: obiekty A22 i strony A23).

## (a) Cel
Przeniesienie skilla, źródła wiedzy, agenta, procesu, usługi albo serwera MCP między instalacjami jako plik JSON.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A06, A07, A08, A10, A14, A22, A33 `local_commands` (komendy w paczkach), core.

## (c) Jak działa
1. Eksport zapisuje konfigurację elementu i listę `refs` z odwołaniami do innych elementów (id, rodzaj, nazwa).
2. Import szuka każdego odwołania po nazwie w docelowej instalacji i podmienia identyfikatory w treści.
3. Brakujący element kończy import błędem 422 z prośbą o utworzenie go najpierw. Nic nie jest nadpisywane, a nazwa zajęta = konflikt.
4. Odwołania do poświadczeń to nazwy bez sekretów. Samo poświadczenie (`abpm.credential/1`) też można wyeksportować: niesie rodzaj i ustawienia (adresy, zakresy), a import tworzy szablon bez sekretu do uzupełnienia.
5. Serwer MCP (`abpm.mcp/1`): nazwy zmiennych env bez wartości (po imporcie do uzupełnienia), folder po nazwie. Polecenie stdio nie startuje przy imporcie.

6. Paczka (`abpm.package/1`, `packages.py`): lista wpisów `{kind, name, file}`, gdzie `file` to zwykły eksport elementu. Tworzenie zbiera zależności po `refs` i po `object_key` stron (`resolve`), poświadczenia i niewidoczne elementy zostają poza paczką jako `external`. Paczka jest zapisana w `transfer_packages` (właściciel albo administrator może ją pobrać ponownie i usunąć).
7. Import paczki tworzy wpisy w kolejności `ORDER` (obiekty, usługi, MCP, wiedza, skille, agenci, procesy, strony), każdy w punkcie zapisu. Odwołania szuka po nazwie, więc trafiają w świeżo utworzone albo istniejące elementy. Istniejący element jest pominięty (`skipped`), błąd elementu (`failed`) nie zatrzymuje reszty. Obiekty, strony i procesy są publikowane.
8. Komenda lokalna (`abpm.command/1`, tylko `command.manage`): cała definicja bez stanu włączenia, w paczce i katalogu rozpoznawana po identyfikatorze (`cmd:<id>` w skillu). Paczka ze skillem zabiera jego komendy, podgląd importu pokazuje pełną linię komendy z katalogiem roboczym, a brak komendy skilla widać w `missing`. Import tworzy ją włączoną (inaczej skill by się nie zapisał), audyt `local_command.import`.
9. Format dostawcy (`provider.py`): agent z wybranymi skillami jako ZIP gotowy do rozpakowania w innym projekcie (Claude Code, Copilot, Cursor albo `AGENTS.md`). Niesie rolę, zadanie, zasady i instrukcje skilli, a narzędzia, MCP, wiedza i poświadczenia z XBPM zostają poza nim (lista w `README.md`).

## (d) Granice
- Obiekty i strony mają własny eksport w swoich modułach. Wyzwalacze: tylko harmonogram i webhook (`abpm.trigger/1`, bez tokenu, po imporcie wyłączone, bez poświadczeń). Przewodnik (`abpm.guide/1`) jedzie w paczce na końcu, jego kroki szukają elementów po nazwie. Zbiorczy plik `mcpServers` obsługuje moduł A08.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/transfer`
