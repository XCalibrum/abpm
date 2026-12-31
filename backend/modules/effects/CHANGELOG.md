# CHANGELOG — A41 effects

## 0.5.0 (2026-12-31)
- Skutek pokazuje środowisko, do którego poszło wywołanie (migracja 0147).

## 0.4.0 (2026-12-31)
- Skutek pamięta środowisko usługi (migracja 0146).

## 0.3.0 — 2026-12-26
- Poczekalnia (etap 2 „Cofania świata”): `WaitingRoom` z odłożeniem, zatrzymaniem, wysłaniem po czasie i decyzją człowieka przy wyniku niepewnym. Migracja `0117`.
- Stany `waiting`, `sending`, `stopped`, `unsent`, pola `kind`, `send_at`, `undecided` i `can_decide` w API, `GET /api/effects/waiting`, `POST /api/effects/{id}/stop` i `/resolve`.
- Wiadomości agentów są w dzienniku (rodzaj `mail`), bez treści.

## 0.2.0 — 2026-12-26
- Zapis zamiaru przed wywołaniem. Awaria API w trakcie wywołania zostawia wpis „niepewny” zamiast żadnego.

## 0.1.1 — 2026-12-26
- Dziennik skutków odmawia wpisu z przebiegu próbnego (bliźniak, A43).

## 0.1.0 — 2026-12-25
- Dziennik skutków (etap 1 „Cofania świata”, sama obserwacja): tabela `effects`, zapis z `ServiceGateway`, lista skutków przebiegu procesu i agenta.
