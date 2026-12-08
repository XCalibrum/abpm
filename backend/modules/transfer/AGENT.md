# A24: transfer (eksport i import)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (wzór: obiekty A22 i strony A23).

## (a) Cel
Przeniesienie skilla, źródła wiedzy, agenta, procesu, usługi albo serwera MCP między instalacjami jako plik JSON.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A06, A07, A08, A10, A14, A22, core.

## (c) Jak działa
1. Eksport zapisuje konfigurację elementu i listę `refs` z odwołaniami do innych elementów (id, rodzaj, nazwa).
2. Import szuka każdego odwołania po nazwie w docelowej instalacji i podmienia identyfikatory w treści.
3. Brakujący element kończy import błędem 422 z prośbą o utworzenie go najpierw. Nic nie jest nadpisywane, a nazwa zajęta = konflikt.
4. Poświadczenia występują w pliku tylko jako nazwa, bez sekretów. Poświadczenia trzeba mieć po stronie docelowej.
5. Serwer MCP (`abpm.mcp/1`): nazwy zmiennych env bez wartości (po imporcie do uzupełnienia), folder po nazwie. Polecenie stdio nie startuje przy imporcie.

## (d) Granice
- Obiekty i strony mają własny eksport w swoich modułach. Wyzwalacze i poświadczenia nie są eksportowane. Zbiorczy plik `mcpServers` obsługuje moduł A08.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/transfer`
