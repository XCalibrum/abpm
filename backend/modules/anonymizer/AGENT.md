# A13 — anonymizer

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** adaptacja idei `redaction.py` z xbpm (tam sekrety; tu dane osobowe).

## (a) Cel
Zamaskować dane osobowe w tekście zapisywanym do pamięci agentów (opcja agenta „anonimizuj”).

## (b) Kontrakt
**provides:** `anonymize(text)`. **requires:** brak.

## (c) Jak działa
1. Wzorce w kolejności: e-mail, IBAN, karta (Luhn), PESEL, NIP (sumy kontrolne — liczba bez poprawnej sumy zostaje), telefon, IPv4.
2. Ta sama wartość → ten sam znacznik w całym tekście (`[EMAIL-1]`), różne → kolejne numery.
3. Sekrety (hasła, tokeny) maskuje `app.core.redaction` — oba mechanizmy działają razem w A12.

## (d) Granice
- Nie rozpoznaje imion, nazwisk ani adresów (wymagałoby modelu NLP) — to świadome ograniczenie.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/anonymizer`
