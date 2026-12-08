# Jak współtworzyć ABPM

## Zanim zaczniesz

- ABPM nie jest open source w rozumieniu OSI. Zasady korzystania opisuje [LICENSE.md](LICENSE.md).
- Każdy autor zmiany akceptuje umowę [CLA](docs/wydanie/CLA.md). Bez tego nie możemy przyjąć zmiany.
- Większą zmianę najpierw opisz w zgłoszeniu (issue), żeby uzgodnić kierunek.
- Podatności zgłaszaj prywatnie, zobacz [SECURITY.md](SECURITY.md).

## Uruchomienie

```
npm run setup
npm run dev
```

API działa pod http://localhost:8100, interfejs pod http://localhost:5180.

## Zasady

Pełne konwencje są w [docs/AGENT-COMMON.md](docs/AGENT-COMMON.md), architektura w
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Najważniejsze:

- Każdy moduł ma kartę `AGENT.md`, `manifest.json` i `CHANGELOG.md`. Z innego modułu korzystaj tylko przez to,
  co deklaruje jako udostępniane.
- Nowa funkcjonalność rozszerza też „Narzędzia ABPM” (moduł `builder`).
- Teksty w interfejsie, komunikatach i opisach narzędzi: bez długiego myślnika i bez średnika między zdaniami.

## Przed wysłaniem zmiany

```
npm test
npm run lint
```

- Testy i lint muszą przechodzić.
- Nowy plik źródłowy ma nagłówek licencji. Dopisze go `node scripts/check-headers.mjs --fix`.
- Po zmianie zależności odśwież listę licencji: `backend/.venv/Scripts/python scripts/licenses.py`.
- Do zmiany zachowania dodaj test.
- Nie dodawaj do repozytorium sekretów, baz danych, logów ani prawdziwych danych osób i firm. Dane przykładowe
  muszą być zmyślone, a adresy e-mail i URL w domenach `example.com`, `example.org` albo `.local`.
- Nowa zależność musi mieć licencję MIT, BSD, Apache 2.0, ISC, MPL 2.0 albo PSF.

## English

Contributions require accepting the [CLA](docs/wydanie/CLA.md). Run `npm test` and `npm run lint` before opening
a pull request. Never commit secrets or real personal or company data.
