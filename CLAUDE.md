# Kafelki – notatki projektu (czytaj na początku każdej pracy)

Dodatkowe raporty do Subiekta GT w przeglądarce, **produkt na sprzedaż** (dodatkowy dochód właściciela).

## Zasada pracy z notatkami
Po każdej zmianie dopisz ją do `CHANGELOG.md`, a gdy zmienia się stan, decyzje albo plany, popraw ten plik.
Do repozytorium nie trafiają: hasła, adresy serwerów, nazwy kontrahentów ani liczby z bazy klienta.

## Jak rozmawiać z właścicielem
Po polsku, krótko, bez żargonu. Liczba bez wyjaśnienia jest dla niego bezwartościowa: przy każdej ma być
okres, skąd się wzięła i co z nią zrobić. Żadnych prognoz, tylko fakty. Każda tabela: sortowanie i zmiana
szerokości kolumn. Filtry dat zapamiętane. Uruchomienie łatwe dla laika. Exe nie budować bez prośby.

## Uruchomienie i testy
- `python app.py` (port z `config.ini`, domyślnie 8090); w aplikacji Claude: preview `kafelki`
  (`..\.claude\launch.json`, jest poza repozytorium).
- `python test_app.py` – testy bez bazy; `python test_app.py --baza` – także na bazie z `config.ini`.
- `python pakiet.py` – paczka `dist/Kafelki.zip`. **Nowy plik programu trzeba dopisać do listy w `pakiet.py`.**
- Serwer trzyma stary kod i szablony: po zmianie restart.
- Do oglądania ekranów: druga instancja na innym porcie z tymczasowym configiem (`KAFELKI_CONFIG=...`),
  z testowym hasłem. Nie ustawiać ani nie wpisywać hasła do prawdziwej instancji.

## Pliki
| Plik | Co robi |
|---|---|
| `app.py` | Flask, adresy `/api/...`, nazwy grup, zapis pulpitu i własnych raportów |
| `account.py`, `db.py` | logowanie, ustawienia, połączenie z bazą |
| `reports.py` | gotowe raporty (SQL + funkcje liczące), przegląd, katalog menu `CATALOG` |
| `builder.py` | kreator własnych raportów (lista dozwolonych pól) |
| `query.py`, `stock.py`, `settle.py` | kafelki pulpitu: sprzedaż/zakupy, magazyn, rozrachunki |
| `static/app.js`, `tiles.js`, `builder.js`, `app.css` | interfejs |

Lokalne, poza repozytorium: `config.ini`, `pulpit.json`, `moje_raporty.json`, `grupy.json` (nazwy grup towarów).

## Dane Subiekta GT – co trzeba wiedzieć
- Pozycje do dokumentu: `COALESCE(ob_DokHanId, ob_DokMagId)`. Wariant z `OR` zawiesza zapytanie.
- Netto ze znakiem `ISNULL(ob_Znak,1)`; koszt to `ob_WartMag`.
- `dok_MagRuch` nie nadaje się do wyceny; wartość zapasu = stan × ostatnia cena zakupu netto.
- Rozrachunki: `nz__Finanse` typ 39/40, `nzf_Wartosc` = pozostało. Zgadza się z widokami Subiekta, ale bywa
  pełne starych, nierozliczonych pozycji, więc świeże (do roku) pokazujemy osobno.
- Typy dokumentów: 1 FZ, 2 FS, 5 KFZ, 6 KFS, 10 PZ, 11 WZ, 14 ZW, 21 PA.
- Grupy towarów bywają samymi numerami, stąd `grupy.json`.
- Sprzedaż z nabywcą to zwykle mała część paragonów; raporty klientów mówią to wprost.
- Baza tylko do odczytu (wyłącznie SELECT). Na serwerze nic nie zmieniać bez zgody.

## Progi przyjęte przez nas (można zmieniać)
Co zamówić: min. 3 szt. sprzedane w 90 dni, bez kaucji. Asortyment: „dobrze schodzi” ≥10 szt./90 dni,
wysoka marża ≥45%, porównanie z tymi samymi dniami rok wcześniej. Ceny do poprawy: marża <10%.

## Konkurencja (stan z 28.12.2026, ze stron producentów)
Artoit: ok. 60 gotowych raportów, ok. 690 zł netto/rok, program Windows. vizQa: dashboardy w abonamencie
ok. 1600 zł/mies. Żaden nie pokazuje kreatora dla użytkownika – to nasz wyróżnik obok prostoty i telefonu.

## Otwarte sprawy
- Właściciel ma sprawdzić należności na kilku dokumentach w Subiekcie.
- Niesprawdzone: inny komputer, prawdziwy telefon, przycisk „Pobierz do Excela” po przebudowie,
  liczby wobec zestawień Subiekta.
- Przed sprzedażą: konto SQL tylko do odczytu zamiast `sa`, nazwa i cena produktu, licencjonowanie.
- Nie zrobione z listy konkurencji: prognozy (właściciel nie chce), kasa i bank, limity kredytowe,
  stany min/max, raporty księgowe, wiele magazynów.
