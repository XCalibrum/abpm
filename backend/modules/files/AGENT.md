# A25: files (magazyn plików)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy.

## (a) Cel
Pliki binarne (obraz, PDF, archiwum) z nazwą i typem zawartości, wspólne dla usług i bazy obiektów.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, core.

## (c) Jak działa
1. Bajty leżą w tabeli `stored_files` (kolumna `data` ładowana dopiero przy pobraniu), limit 10 MB.
2. Na zewnątrz krąży tylko opis pliku `{"id", "name", "content_type", "size"}`. Odpowiedź usługi z plikiem ma
   `body = {"$file": opis}`, pole obiektu typu `file` przechowuje sam opis.
3. `GET /api/files/{id}`: obrazy rastrowe i PDF inline (podgląd), reszta i `?download=1` jako załącznik.
   Zawsze `nosniff` i CSP `sandbox` (SVG z zewnątrz nie wykona skryptu).
5. Ikony elementów (`icons.py`, tabela `element_icons`): para rodzaj + id elementu, mały obraz na kafelek
   (kadr i zmniejszenie robi edytor w przeglądarce), oryginał i kadr do ponownej edycji. Typ po bajtach (PNG, JPEG,
   WebP, GIF), SVG odrzucane. `GET /api/icons` zwraca mapę wersji, obraz pod `?v=` jest niezmienny (długi cache).
6. Biblioteka zdjęć (`images.py`, tabela `image_library`): wspólne zdjęcia formularzy, obiektów i stron. Typ po bajtach (SVG odrzucane), wymiary z nagłówka, limit 10 MB. `GET /api/images/{id}/file` jest publiczny (bez logowania, długi cache z `?v=`), lista, wgranie i zmiana nazwy wymagają `form.use`, usuwa autor lub administrator (bez sprawdzania użycia). Kadr i szerokość trzyma element ze zdjęciem, oryginał zostaje.
4. `is_binary(typ, bajty)`: o pliku decyduje typ zawartości, a bez niego bajty (NUL, niepoprawny UTF-8).

## (d) Granice
- Nie zna obiektów ani usług. Kto zapisuje plik, ten trzyma jego opis.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/files`
