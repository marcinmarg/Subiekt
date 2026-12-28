# Kafelki – notatki projektu (czytaj na początku każdej pracy)

Dodatkowe raporty do Subiekta GT w przeglądarce, **produkt na sprzedaż** (dodatkowy dochód właściciela).

## Zasada pracy z notatkami
Po każdej zmianie dopisz ją do `CHANGELOG.md`, a gdy zmienia się stan, decyzje albo plany, popraw ten plik.
Do repozytorium nie trafiają: hasła, adresy serwerów, nazwy kontrahentów ani liczby z bazy klienta.

Repozytorium: https://github.com/marcinmarg/Subiekt, gałąź `main`, wersje jako tagi `vX.Y.Z`.
Jest **publiczne** (decyzja właściciela z 28.12.2026), więc wszystko, co tu zapisane, widzi każdy.

## Jak rozmawiać z właścicielem
Po polsku, krótko, bez żargonu. Liczba bez wyjaśnienia jest dla niego bezwartościowa: przy każdej ma być
okres, skąd się wzięła i co z nią zrobić. Żadnych prognoz, tylko fakty. Każda tabela: sortowanie i zmiana
szerokości kolumn. Filtry dat zapamiętane. Uruchomienie łatwe dla laika. Exe nie budować bez prośby.

## Uruchomienie i testy
- `python app.py` (port z `config.ini`, domyślnie 8090); w aplikacji Claude: preview `kafelki`
  (`..\.claude\launch.json`, jest poza repozytorium).
- `python test_app.py` – testy bez bazy; `python test_app.py --baza` – także na bazie z `config.ini`.
  Części `--baza kafelki`, `--baza raporty`, `--baza kreator` puszczaj równolegle (razem ok. pół minuty).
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

- Kasa: `nz__Finanse` typ 17 KP, 18 KW. RW to typ dokumentu 13, PW 12. Godzina paragonu: `dok_FiskalizacjaData`.
- Karta (`dok_KwKarta`) bywa pusta, bo kasa zapisuje wszystko jako gotówkę.

## Wygląd (od 1.1.0)
Właściciel odrzucił: granatowe menu, kolorowy pasek nagłówka i kafle w pełnych, ciemnych kolorach („sprzed 15 lat”),
a wcześniej wersję bez kolorów („nijaka”). Obowiązuje: biały panel na szarym tle, pastelowe kafle, jeden mocny
kafel na przeglądzie, kolor sekcji w `--tone`/`--tint`, bez ramek i cieni. Zmienne kolorów są na górze `app.css`.
Oceny w tabelach (Inwestuj, Stoi…) koloruje lista `BADGES` w `tiles.js`: nową ocenę trzeba tam dopisać.

## Progi przyjęte przez nas (można zmieniać)
Co zamówić: min. 3 szt. sprzedane w 90 dni, bez kaucji. Asortyment: „dobrze schodzi” ≥10 szt./90 dni,
wysoka marża ≥45%, porównanie z tymi samymi dniami rok wcześniej. Ceny do poprawy: marża <10%.
Stan minimalny: 14 dni sprzedaży. Nowy towar: pierwszy zakup w ostatnich 120 dniach.

## Konkurencja (stan z 28.12.2026, ze stron producentów)
Artoit: ok. 60 gotowych raportów, ok. 690 zł netto/rok, program Windows. vizQa: dashboardy w abonamencie
ok. 1600 zł/mies., bez samodzielnej edycji. natopie.pl: jeden zestaw raportów, 710 zł. Netsetup: stany minimalne, 590 zł,
zapisuje je do Subiekta (my tylko czytamy). Itdoors Eyes: 199 zł, wysyłka raportów mailem, opis sugeruje własne raporty.
Poza Itdoors żaden nie pokazuje kreatora dla użytkownika – to nasz wyróżnik obok prostoty i telefonu.

## Otwarte sprawy
- Właściciel ma sprawdzić należności na kilku dokumentach w Subiekcie.
- Niesprawdzone: inny komputer, prawdziwy telefon,
  liczby wobec zestawień Subiekta.
- Przed sprzedażą: konto SQL tylko do odczytu zamiast `sa`, nazwa i cena produktu, licencjonowanie.
- Nie zrobione z listy konkurencji: prognozy (właściciel nie chce), stan konta bankowego, limity
  kredytowe, zapis stanów minimalnych do Subiekta, raporty mailem, raporty księgowe, wiele firm i magazynów.
