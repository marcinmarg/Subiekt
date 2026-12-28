# Kafelki – notatki projektu (czytaj na początku każdej pracy)

Dodatkowe raporty do Subiekta GT w przeglądarce, **produkt na sprzedaż** (dodatkowy dochód właściciela).

## Zasada pracy z notatkami
Po każdej zmianie dopisz ją do `CHANGELOG.md`, a gdy zmienia się stan, decyzje albo plany, popraw ten plik.
Do repozytorium nie trafiają: hasła, adresy serwerów, nazwy kontrahentów ani liczby z bazy klienta.

Repozytorium: https://github.com/marcinmarg/Subiekt, gałąź `main`, wersje jako tagi `vX.Y.Z`.
Jest **publiczne** (decyzja właściciela z 28.12.2026), więc wszystko, co tu zapisane, widzi każdy.

## Jak rozmawiać z właścicielem
Po polsku, krótko, bez żargonu. Liczba bez wyjaśnienia jest dla niego bezwartościowa: przy każdej ma być
okres, skąd się wzięła i co z nią zrobić. Żadnych prognoz, tylko fakty; wyjątek na jego prośbę:
raport zamówień, który zawsze pokazuje swoją trafność. Każda tabela: sortowanie i zmiana
szerokości kolumn. Filtry dat zapamiętane. Uruchomienie łatwe dla laika. Exe nie budować bez prośby.

## Uruchomienie i testy
- `python app.py` (port z `config.ini`, domyślnie 8090); w aplikacji Claude: preview `kafelki`
  (`..\.claude\launch.json`, jest poza repozytorium).
- `python test_app.py` – testy bez bazy; `python test_app.py --baza` – także na bazie z `config.ini`.
  Części `--baza kafelki`, `--baza raporty`, `--baza kreator`, `--baza wykluczenia` puszczaj równolegle (razem ok. pół minuty).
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
| `orders.py` | zamówienie na tydzień, 2 tygodnie albo miesiąc; metoda i wyniki testu na historii w opisie pliku |
| `exclude.py` | wykluczone firmy: dokleja filtr do każdego zapytania |
| `builder.py` | kreator własnych raportów (lista dozwolonych pól) |
| `query.py`, `stock.py`, `settle.py` | kafelki pulpitu: sprzedaż/zakupy, magazyn, rozrachunki |
| `static/app.js`, `tiles.js`, `builder.js`, `presets.js`, `exclude.js`, `trends.js`, `app.css` | interfejs; `presets.js` to gotowe zestawienia, czyli definicje kreatora |

Lokalne, poza repozytorium: `config.ini`, `pulpit.json`, `moje_raporty.json`, `grupy.json` (nazwy grup towarów),
`wykluczone.json` (firmy, których raporty nie liczą), `uzytkownicy.json` (konta).

## Wykluczone firmy
Filtr działa, bo każde zapytanie pisze `dok__Dokument d` i `nz__Finanse f` (dokładnie te aliasy). Test pilnuje tego
w całym kodzie. Świadomy wyjątek oznacza się `dok__Dokument /*wszystkie*/ d` (ostatnia cena zakupu do wyceny zapasu).
Gdy coś jest wykluczone, w nagłówku każdej strony widać „Bez N firm”.

## Wchodzenie w grupę i wykresy
Adres `#raport/nazwa grupy` pokazuje towary grupy. Raport dostaje to po dopisaniu do `GROUPED` i obsłużeniu `p["group"]`
w `build()`; test sprawdza, że suma towarów = wiersz grupy. Wykresy (`static/trends.js`) dostają z `/api/days` sumy dzienne
z 6 lat i liczą resztę w przeglądarce; trwający okres porównują z tymi samymi dniami. Drugie zestawienie: `trendRelation()` decyduje, czy pokazać zmianę,
udział czy nic. Druga skala to życzenie właściciela („na jednym wykresie”), dlatego jest przy niej ostrzeżenie. `trendOverlay()` nakłada na oba
zestawienia inny rok. Liczenie sprawdza Node w `test_app.py`.

## Szukanie serwera i logowanie
`account.py` pyta sieć (UDP 1434, SQL Server Browser), a bazy Subiekta poznaje po tabeli `dok__Dokument`.
Logowanie loginem i hasłem z Subiekta: nie robimy. Hasła w `pd_Uzytkownik` mają nieudokumentowany zapis i nie wolno
ich rozszyfrowywać; oficjalna droga to Sfera (płatna licencja). Zamiast tego: lista z Subiekta (`uz_Status = 1`)
i osobne hasła w `uzytkownicy.json` obok `config.ini`. Decyzja właściciela: wszyscy widzą te same raporty.
Konto bez `user` w sesji to właściciel (hasło główne); tylko ono przechodzi przez `owner_only()`.
Pulpit, własne raporty i wykluczone firmy są wspólne dla wszystkich.

## Dane Subiekta GT – co trzeba wiedzieć
- Pozycje do dokumentu: `COALESCE(ob_DokHanId, ob_DokMagId)`. Wariant z `OR` zawiesza zapytanie.
- Netto ze znakiem `ISNULL(ob_Znak,1)`; koszt to `ob_WartMag`.
- `dok_MagRuch` nie nadaje się do wyceny; wartość zapasu = stan × ostatnia cena zakupu netto.
- Rozrachunki: `nz__Finanse` typ 39/40, `nzf_Wartosc` = pozostało. Zgadza się z widokami Subiekta, ale bywa
  pełne starych, nierozliczonych pozycji, więc świeże (do roku) pokazujemy osobno.
- Typy dokumentów: 1 FZ, 2 FS, 5 KFZ, 6 KFS, 10 PZ, 11 WZ, 14 ZW, 21 PA.
- Zwroty ZW mają w pozycjach dodatni znak: dodane do typów sprzedaży podniosłyby ją. Dlatego nie ma ich w Ustawieniach,
  a sprzedaż nie jest o nie pomniejszona (pokazuje je raport „Zwroty i korekty”).
- Grupy towarów bywają samymi numerami, stąd `grupy.json`.
- Sprzedaż z nabywcą to zwykle mała część paragonów; raporty klientów mówią to wprost.
- Baza tylko do odczytu (wyłącznie SELECT). Na serwerze nic nie zmieniać bez zgody.

- Kasa: `nz__Finanse` typ 17 KP, 18 KW. RW to typ dokumentu 13, PW 12. Godzina paragonu: `dok_FiskalizacjaData`.
- Karta (`dok_KwKarta`) bywa pusta, bo kasa zapisuje wszystko jako gotówkę.

## Wygląd (od 1.2.0 domyślnie ciemny, na prośbę właściciela)
Właściciel odrzucił: granatowe menu, kolorowy pasek nagłówka i kafle w pełnych, ciemnych kolorach („sprzed 15 lat”),
a wcześniej wersję bez kolorów („nijaka”). Obowiązuje: ciemny panel, głębokie, ale kolorowe kafle, jeden mocny
kafel na przeglądzie, kolor sekcji w `--tone`/`--tint`, bez ramek i cieni. Jasny wygląd włącza przycisk
na dole menu. Oba zestawy kolorów są na górze `app.css`, także dla wykresów; nie wpisuj kolorów na sztywno.
Logowanie i ustawienia mają swoje w `base.html`.
Oceny w tabelach (Inwestuj, Stoi…) koloruje lista `BADGES` w `tiles.js`: nową ocenę trzeba tam dopisać.

## Progi przyjęte przez nas (można zmieniać)
Braki na półce: min. 3 szt. sprzedane w 90 dni, bez kaucji. Asortyment: „dobrze schodzi” ≥10 szt./90 dni,
wysoka marża ≥45%, porównanie z tymi samymi dniami rok wcześniej. Ceny do poprawy: marża <10%.
Zamówienie: „Pewne” to sprzedaż w ≥8 z 13 tygodni, „Prawdopodobne” 5–7, „Niepewne” 3–4 (poza kosztem).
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
- Zamówienie nie odejmuje otwartych zamówień do dostawców (ZD) i nie zna dni, w których towaru zabrakło.
- Przed sprzedażą: konto SQL tylko do odczytu zamiast `sa`, nazwa i cena produktu, licencjonowanie.
- Nie zrobione z listy konkurencji: stan konta bankowego, limity
  kredytowe, zapis stanów minimalnych do Subiekta, raporty mailem, raporty księgowe, wiele firm i magazynów.
