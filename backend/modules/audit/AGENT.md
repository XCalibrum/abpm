# A04 — audit (dziennik zdarzeń)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** kopia — xbpm `modules/audit` (`service.py`, `router.py`,
model `AuditLog` z `data_model`); zmiany: `instance_id` → `run_id`, aktor `agent` zamiast `ai`,
uprawnienia z A03.

## (a) Cel
Zapis każdej akcji (użytkownik, system, agent, API) z sanitizacją oraz przegląd i eksport.

## (b) Kontrakt
**provides**
- `record(session, action=…, actor_type=…, actor_id=…, outcome=…, target_type=…, target_id=…, run_id=…, data=…, ip=…)`
- `query(session, AuditQuery, limit, offset)`, `to_dict`, `export_csv`, `export_json`
- encje: `AuditLog`, `ActorType`
- API: `GET /api/audit`, `GET /api/audit/export?format=json|csv` (uprawnienie `audit.read`)

**requires:** core (db, redaction, timeparam) · **api_requires:** A03

## (c) Jak działa
1. Dane wpisu przechodzą przez `redact` i limit rozmiaru (`MAX_DATA_CHARS`).
2. Wpis zapisuje się w transakcji akcji — razem z nią albo wcale.
3. CSV chroniony przed formułami arkusza (`=`, `+`, `-`, `@`).
4. Eksport sam jest audytowany; nagłówek `X-Export-Truncated: 1|0`.
5. `run_id` wiąże wpis z uruchomieniem agenta/procesu (audyt wywołań narzędzi — A09).

## (d) Granice — czego moduł NIE robi
- Nie przechowuje pełnych rozmów ani wyników agentów — tylko identyfikatory i sanitizowane szczegóły.
- Brak ekranu audytu w UI (dojdzie w trybie zaawansowanym, gdy będą uruchomienia).

## (e) Kryteria akceptacji i testy
- [x] sekrety maskowane; duże dane obcinane
- [x] filtry (`outcome`, `action`, `run_id`) i eksport CSV/JSON
- [x] eksport audytowany, z nagłówkiem obcięcia
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/audit`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 0 p.3; ryzyko „audyt każdego wywołania narzędzia”
