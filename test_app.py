"""python test_app.py  (bez bazy)   |   python test_app.py --baza [kafelki|raporty|kreator|wykluczenia]  (na żywej bazie; części można puścić równolegle)"""
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

TMP = tempfile.mkdtemp()
REAL_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.ini")
os.environ["KAFELKI_CONFIG"] = os.path.join(TMP, "config.ini")  # testy nie ruszają prawdziwych ustawień

import app as web
import builder
import db
import account
import exclude
import orders
import pakiet
import query
import reports
import settle
import stock


def check_offline():
    for m in query.MEASURES:
        for d in query.DIMENSIONS:
            sql, params = query.build({"measure": m, "dimension": d, "text": "x'; DROP TABLE a--", "below_cost": True},
                                      "2026-12-01", "2026-12-31", [21, 2])
            assert sql.count("?") == len(params), (m, d)
            assert "DROP" not in sql and sql.startswith("SELECT"), (m, d)
    assert params[-1] == "%x'; DROP TABLE a--%"
    for bad in ({"measure": "netto; --", "dimension": "towar"}, {"measure": "netto", "dimension": "x"}):
        try:
            query.build(bad, "2026-12-01", "2026-12-31", [21])
        except ValueError:
            continue
        raise AssertionError(bad)

    sql, params = query.build({"measure": "zakupy", "dimension": "klient", "below_cost": True},
                              "2026-12-01", "2026-12-31", [21], [1, 5])
    assert params[:2] == [1, 5] and "ob_WartMag >" not in sql and sql.count("?") == len(params)
    sql, params = stock.snapshot_sql(dt.datetime(2026, 1, 1), [21, 2], [1])
    assert sql.count("?") == len(params)
    check_reports()
    check_settlements()
    check_ready_reports()
    check_builder()
    check_exclude()
    check_orders()
    check_trends()

    check_access()
    check_package()
    print("OK: testy bez bazy")


FORM = {"server": "s", "database": "b", "user": "u", "password": "sql", "sales": "21,2", "purchases": "1",
        "app_password": "testowe-haslo-1"}
PHONE = {"environ_base": {"REMOTE_ADDR": "192.168.1.50"}}


def check_access():
    if os.path.exists(db.config_path()):
        os.remove(db.config_path())
    owner = web.app.test_client()
    # przed ustawieniem hasła: tylko ten komputer
    assert owner.get("/").headers["Location"] == "/ustawienia"
    assert owner.get("/ustawienia").status_code == 200
    assert owner.get("/", **PHONE).status_code == 403
    assert owner.get("/ustawienia", headers={"Host": "zla-strona.pl"}).status_code == 403
    assert owner.post("/api/settings", data="x", content_type="text/plain").status_code == 400
    assert owner.post("/api/settings", json={**FORM, "app_password": "krotkie"}).status_code == 400
    assert owner.post("/api/settings", json={**FORM, "sales": "1;drop"}).status_code == 400
    assert owner.post("/api/settings", json=FORM).status_code == 200
    assert "testowe-haslo-1" not in open(db.config_path(), encoding="utf-8").read()

    assert owner.get("/").status_code == 200
    assert owner.put("/api/layout", json=[{"measure": "hack"}]).status_code == 400
    assert owner.put("/api/layout", data="[]", content_type="text/plain").status_code == 400
    assert web.clean_layout([{"measure": "netto", "dimension": "towar", "view": "tabela", "w": 99, "x": 1}])[0]["w"] == 12
    assert 'value="sql"' not in owner.get("/ustawienia").get_data(as_text=True)

    phone = web.app.test_client()
    assert phone.get("/", **PHONE).headers["Location"] == "/login"
    assert phone.post("/api/tile", json={}, **PHONE).status_code == 401
    assert phone.post("/login", json={"password": "zle"}, **PHONE).status_code == 401
    assert phone.post("/login", json={"password": "testowe-haslo-1"}, **PHONE).status_code == 200
    assert phone.get("/", **PHONE).status_code == 200
    # zalogowany z sieci nie zmienia ustawień
    assert phone.get("/ustawienia", **PHONE).status_code == 403
    assert phone.post("/api/settings", json=FORM, **PHONE).status_code == 403
    for path in ("servers", "databases"):
        assert phone.post("/api/settings/" + path, json=FORM, **PHONE).status_code == 403
        assert owner.post("/api/settings/" + path, data="x", content_type="text/plain").status_code == 400
    # zapisane hasło SQL nie idzie do innego serwera
    saved = {"server": "S", "password": "sql"}
    assert account._connection_from({**FORM, "password": ""}, saved)["password"] == "sql"
    try:
        account._connection_from({**FORM, "server": "obcy", "password": ""}, saved)
        raise SystemExit("hasło poszłoby do obcego serwera")
    except ValueError:
        pass
    answer = "ServerName;KASA;InstanceName;INSERTGT;IsClustered;No;Version;15.0;tcp;1433;;ServerName;KASA;InstanceName;MSSQLSERVER;;"
    junk = "ServerName;<b>x</b>;InstanceName;A;;ServerName;K};UID=x;InstanceName;B;;śmieci"
    found = account.parse_servers(b"\x05\x00\x00" + (answer + junk).encode("cp1250"), "10.0.0.5")
    assert [x["server"] for x in found] == ["10.0.0.5\\INSERTGT", "10.0.0.5"], found
    # konta z Subiekta z osobnym hasłem
    account.subiekt_users = lambda: {"7": "Jan Testowy (JT)", "8": "Ewa Testowa (ET)"}
    users = lambda **body: owner.post("/api/settings/users", json=body).status_code
    assert users(id="7", password="krotkie") == 400 and users(id="99", password="haslo-dla-obcego") == 400
    assert users(id="7", password="haslo-testowe-jana") == 200
    assert "haslo-testowe-jana" not in open(account._users_path(), encoding="utf-8").read()
    listed = owner.get("/api/settings/users").json["users"]
    assert [(u["id"], u["access"]) for u in listed] == [("8", False), ("7", True)] and "hash" not in listed[1]
    jan = web.app.test_client()
    page = jan.get("/login").get_data(as_text=True)
    assert "Jan Testowy" in page and "Ewa Testowa" not in page
    for user, password in (("7", "testowe-haslo-1"), ("8", "haslo-testowe-jana"), ("", "haslo-testowe-jana")):
        assert jan.post("/login", json={"user": user, "password": password}).status_code == 401
    assert jan.post("/login", json={"user": "7", "password": "haslo-testowe-jana"}).status_code == 200
    assert "Zalogowano: Jan Testowy" in jan.get("/").get_data(as_text=True)
    # nawet na tym samym komputerze nie zmienia ustawień ani haseł
    assert jan.get("/ustawienia").status_code == 403 and jan.post("/api/settings", json=FORM).status_code == 403
    assert jan.post("/api/settings/users", json={"id": "8", "password": "haslo-testowe-ewy"}).status_code == 403
    assert users(id="7", password="nowe-haslo-jana") == 200 and jan.get("/").status_code == 302  # zmiana hasła wylogowuje
    assert jan.post("/login", json={"user": "7", "password": "nowe-haslo-jana"}).status_code == 200
    assert users(id="7", remove=True) == 200 and jan.get("/").status_code == 302 and account.load_users() == {}
    # nazwy dokumentów zamiast numerów; nieznany numer nie ginie
    page = owner.get("/ustawienia").get_data(as_text=True)
    assert "Paragony (PA)" in page and "Faktury zakupu (FZ)" in page
    assert account._type_choices("purchases", "1,77")[-1] == (77, "Inny dokument (typ 77)", True)
    assert owner.post("/api/settings", json={**FORM, "sales": ""}).status_code == 400
    # nowe hasło wylogowuje pozostałych
    assert owner.post("/api/settings", json={**FORM, "app_password": "inne-haslo-22"}).status_code == 200
    assert phone.get("/", **PHONE).status_code == 302
    for _ in range(5):
        assert phone.post("/login", json={"password": "zle"}, **PHONE).status_code == 401
    assert phone.post("/login", json={"password": "inne-haslo-22"}, **PHONE).status_code == 429


def check_package():
    names = zipfile.ZipFile(pakiet.build(os.path.join(TMP, "k.zip"))).namelist()
    assert "Kafelki/app.py" in names
    assert not [n for n in names if n.endswith((".ini", ".json")) or "test" in n], names


def check_reports():
    today = dt.datetime(2026, 12, 28)
    old, new = dt.datetime(2024, 1, 1), dt.datetime(2026, 12, 1)
    #       symbol, nazwa, grupa, stan, rez, sprzedane, ost. sprzedaż, ost. zakup, cena, dostawca
    rows = [("A", "stary", "g", 5, 0, 0, old, old, 10, "X"),
            ("B", "nowy zakup", "g", 5, 0, 0, None, new, 10, "X"),
            ("C", "schodzi", "g", 3, 1, 90, new, new, 2, "Y"),
            ("D", "duzo", "h", 100, 0, 9, new, old, None, None)]
    idle = stock.report("zalegajace", rows, today, 365, 30, "", 10)
    assert [r[0] for r in idle["rows"]] == ["A · stary"] and idle["total"] == 50 and "1 towarów bez ceny" in idle["note"]
    order = stock.report("zamowienia", rows, today, 90, 30, "", 10)
    # C: 1 szt. dziennie, wolne 2, na 30 dni brakuje 28
    assert order["rows"] == [["C · schodzi", "Y", 2.0, 90.0, 2, 28, 56.0]], order["rows"]
    groups = stock.report("zapas", rows, today, 90, 30, "", 1)
    assert groups["count"] == 2 and groups["total"] == 106 and len(groups["rows"]) == 1
    assert stock.report("zalegajace", rows, today, 365, 30, "STARY", 10)["count"] == 1


def check_settlements():
    today = dt.datetime(2026, 12, 28)
    day = lambda back: today - dt.timedelta(days=back)
    #       typ, id, nazwa, dokument, data, termin, kwota, częściowo spłacone
    rows = [(39, 1, "Alfa", "FS 1", day(200), day(100), 100, 0),
            (39, 1, "Alfa", "FS 2", day(20), day(10), 50, 1),
            (39, 1, "Alfa", "FS 3", day(1), day(-7), 25, 0),
            (40, 2, "Beta", "FZ 1", day(40), None, 70, 0)]
    r = settle.report("naleznosci", rows, today, "", 10)
    assert r["rows"] == [["Alfa", 175.0, 150.0, 50.0, 0.0, 100.0, day(100).strftime("%Y-%m-%d")]], r["rows"]
    assert r["total"] == 175 and "67%" in r["note"]
    late = settle.report("przeterminowane", rows, today, "", 10)
    assert [x[0] for x in late["rows"]] == ["FS 1", "FS 2"] and late["total"] == 150
    assert settle.report("zobowiazania", rows, today, "", 10)["rows"][0][4] == 70  # bez terminu liczy od daty
    assert settle.report("naleznosci", rows, today, "beta", 10)["rows"] == []


def check_ready_reports():
    today = dt.datetime(2026, 12, 28)
    day = lambda back: today - dt.timedelta(days=back)
    p = reports.periods(dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 28), "prev")
    assert p["prev_end"] <= p["start"] and p["end"] - p["start"] == p["prev_end"] - p["prev_start"]
    month = reports.periods(dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 28), "prev")
    assert (month["prev_start"], month["prev_end"]) == (dt.datetime(2026, 11, 1), dt.datetime(2026, 11, 29))
    whole = reports.periods(dt.datetime(2026, 11, 1), dt.datetime(2026, 11, 30), "prev")
    assert (whole["prev_start"], whole["prev_end"]) == (dt.datetime(2026, 10, 1), dt.datetime(2026, 11, 1))
    p = reports.periods(dt.datetime(2026, 12, 3), dt.datetime(2026, 12, 28), "prev")
    #       id, data, sprzedawca, klient, netto, koszt
    docs = [(1, day(1), "Ola", None, 100, 60), (2, day(2), "Ola", None, 100, 60), (3, day(30), "Jan", None, 400, 100)]
    r = reports.sales_time(docs, p)
    k = {x["label"]: x for x in r["kpis"]}
    assert k["Sprzedaż netto"]["value"] == 200 and k["Sprzedaż netto"]["delta"] == -50 and k["Zysk"]["value"] == 80
    assert sum(x[2] for x in r["rows"]) == 200 and sum(x[3] for x in r["rows"]) == 400
    assert "o 50,0% mniej" in r["lead"], r["lead"]
    #       symbol, nazwa, grupa, ilość, netto, koszt, strata
    products = [("A", "a", "g", 1, 800, 500, 0), ("B", "b", "g", 1, 150, 160, 10), ("C", "c", "h", 1, 50, 20, 0)]
    assert [x[0] for x in reports.abc(products)["rows"]] == ["A", "B", "C"]
    assert reports.margin(products)["rows"][0][0] == "B · b"
    #        nazwa, pierwszy, ostatni, dokumentów, w roku, rok, poprzedni
    people = [("Stały", day(700), day(5), 30, 12, 900, 800), ("Zniknął", day(600), day(200), 8, 2, 100, 500),
              ("Raz", day(400), day(400), 1, 0, 0, 50)]
    assert [x[1] for x in reports.customers(people, today)["rows"]] == ["Stali", "Utraceni", "Jednorazowi"]
    assert [x[0] for x in reports.lost(people, today)["rows"]] == ["Zniknął"]
    money = [(39, 1, "Alfa", "FS 1", day(10), day(-3), 100, 1), (40, 2, "Beta", "FZ 1", day(10), day(-10), 40, 1),
             (39, 1, "Alfa", "FS 0", day(90), day(60), 999, 0)]
    cash = reports.cashflow(money, today)
    assert [x["value"] for x in cash["kpis"]] == [100, 40, 60] and len(cash["rows"]) == 2
    old = (39, 1, "Alfa", "FS stara", day(900), day(800), 500, 0)
    owed = reports.receivables([*money, old], today)
    assert [k["value"] for k in owed["kpis"]] == [1099, 999, 500, 1599] and owed["rows"][0][0] == "FS 0"
    stock_row = lambda s, qty, sold_at: (s, s, "g", qty, 0, 0, sold_at, None, 5, "x")
    sale = lambda s, qty: (s, s, "g", qty, qty * 10, qty * 4, 0)
    mix = ([sale("A", 20), sale("B", 4), sale("D", 3)], [sale("A", 10), sale("C", 30), sale("D", 9)],
           [stock_row("Z", 7, day(400))])
    assert {x[1][0]: x[0] for x in reports.assortment(mix, today)["rows"]} == {
        "A": "Inwestuj", "B": "Ma potencjał", "C": "Spada", "Z": "Wycofaj"}
    best = reports.bestsellers([("A", "a", 2026, 11, 2, 100), ("B", "b", 2026, 12, 1, 500)], today)
    assert "Listopad" in best["lead"] and best["rows"][0][-1] == 500 and len(best["rows"][0]) == 10
    kinds = [("A", "a", "g", 20, 100, 40, 0), ("B", "b", "g", 2, 100, 40, 0), ("C", "c", "g", 20, 100, 95, 0), ("D", "d", "g", 1, 100, 95, 0)]
    assert [x[0] for x in reports.price_map((kinds, [], []))["rows"]] == list(reports.PRICE_CLASSES)
    worth = reports.stock_return(([sale("A", 10)], [stock_row("A", 10, day(1)), stock_row("B", 100, None), stock_row("C", 1, None)]))
    assert [(x[0][0], x[5]) for x in worth["rows"]] == [("A", 1.2), ("B", 0)] and worth["kpis"][2]["value"] == 500
    fresh = [("A", "a", day(60), 10, 6, 60, 30), ("B", "b", day(60), 10, 0, 0, 0), ("C", "c", day(5), 10, 0, 0, 0), ("D", "d", day(60), 10, 1, 5, 2)]
    assert {x[1][0]: x[0] for x in reports.newcomers(fresh, today)["rows"]} == {
        "A": "Przyjął się", "B": "Stoi", "C": "Za wcześnie", "D": "Idzie powoli"}
    goods = [("A", "ala", "g", 2, 100, 60, 0), ("B", "bob", "h", 1, 50, 20, 0), ("C", "cel", "g", 1, 300, 100, 0)]
    inside = reports.build("by_group", goods, today, {**p, "group": "g"})
    assert [r[0] for r in inside["rows"]] == ["C · cel", "A · ala"] and inside["kpis"][0]["value"] == 400, inside
    season = reports.seasons([("g", 2025, 12, 10), ("g", 2026, 11, 90), ("g", 2024, 12, 5)], today)
    assert season["rows"][0][:4] == ["g", "listopad", 100, 10] and season["rows"][0][-1] == 90
    assert season["chart"]["series"][1]["values"][0] == 5
    payers = [("Alfa", day(50), day(60), 0), ("Alfa", day(50), day(40), 0), ("Beta", day(20), None, 30), ("Beta", day(-5), None, 99)]
    assert reports.punctuality(payers, today)["rows"] == [["Beta", 0, 1, 20, 30], ["Alfa", 1, 1, 5, 0]]
    need = reports.min_stock(([("A", "A", "g", 1, 0, 90, day(1), None, 5, "x")], [("A", 9, "1", None)]))
    assert need["rows"][0][-1] == reports.MIN_DAYS and need["kpis"][0]["value"] == 1
    gone = reports.losses([("A", 13, 2, 20, day(9)), ("A", 12, 1, 5, day(3))])["rows"][0]
    assert gone[1:6] == [2, 20, 1, 5, -15]
    papers = reports.documents([(21, 2, 100, 60, 123, 123, 0), (11, 1, 50, 20, 60, 0, 0), (2, 1, 80, 50, 98, 8, 0)])
    assert [k["value"] for k in papers["kpis"]] == [131, 0, 90]
    assert reports.hours([(9, 3, 30, 1), (None, 4, 9, 2)])["rows"] == [["09:00", 3, 30, 10]]
    pile = reports.running([(1, dt.datetime(2026, 12, 1), "", None, 5, 1), (2, dt.datetime(2026, 12, 3), "", None, 5, 1)], today.replace(day=1), today)
    assert pile["series"][0]["values"][:4] == [5, 5, 10, 10] and pile["series"][0]["values"][28] is None
    changes = reports.price_changes([("A", "a", "X", 10, 12, 5, day(3)), ("B", "b", "X", 10, 10, 5, day(3))])
    assert len(changes["rows"]) == 1 and changes["rows"][0][5] == 10
    assert reports.basket([("a", "b", 5, 10, 20)])["rows"] == [["a", "b", 5, 50]]
    assert [reports.plural(n, "a", "b", "c")[-1] for n in (1, 3, 12, 21, 1294)] == ["a", "b", "c", "c", "b"]
    assert reports.pl(1234567.4) == "1\xa0234\xa0567\xa0zł"
    with web.app.app_context():
        page = web.app.jinja_env.from_string("{{ c|tojson }}").render(c=dict.fromkeys(["b", "a"], 1))
        assert page.index('"b"') < page.index('"a"'), "menu posortowane alfabetycznie"
    assert web.group_label("3", {"3": "Dom"}) == "Dom (3)" and web.group_label("3", {}) == "Grupa 3"
    assert web.group_label("Podstawowa", {}) == "Podstawowa"
    for key, info in reports.CATALOG.items():  # pusta baza nie wywraca żadnego raportu
        reports.build(key, {"assortment": ([], [], []), "cards": ([], []), "yearly": ([], []), "orders": ([], [])}.get(info[4], []), today, p)
    assert reports.overview([], [], [], [], ([], [], []), today)["history"] is None
    h = reports.history([(2025, dt.datetime(2025, 3, 5), 10, 12, 100, 120), (2026, dt.datetime(2026, 1, 2), 20, 20, 200, 200)], today)
    assert h["rows"][0] == ["2026", 20, 20, 200, 200] and h["rows"][1][0] == "2025 (od 05.03)"


def check_builder():
    today = dt.datetime(2026, 12, 28)
    spec = builder.clean({"source": "sprzedaz", "rows": ["towar"], "measures": ["netto", "marza"], "across": "miesiac",
                          "compare": "prev", "product": "a'; DROP TABLE x--", "client": "b", "group": "3", "seller": "Ola",
                          "weekday": "0", "minimum": "10", "chart": "bar", "evil": 1})
    text, params = builder.sql(spec, today, today, [21, 2])
    assert text.count("?") == len(params) and "DROP" not in text and "evil" not in spec
    for bad in ({"source": "x"}, {"source": "sprzedaz", "rows": ["1; DROP"], "measures": ["netto"]},
                {"source": "sprzedaz", "rows": ["towar"], "measures": []},
                {"source": "zakupy", "rows": ["towar"], "measures": ["zysk"]},
                {"source": "sprzedaz", "rows": ["towar"], "measures": ["netto"], "across": "towar"}):
        try:
            builder.clean(bad)
        except ValueError:
            continue
        raise AssertionError(("przeszło", bad))
    # wiersz z bazy: towar, miesiąc, netto, brutto, koszt, ilość, dokumenty, rabat
    now = [("A", "2026-11", 100, 123, 60, 2, 1, 0), ("A", "2026-12", 300, 369, 100, 3, 2, 0), ("B", "2026-12", 5, 6, 1, 1, 1, 0)]
    page = builder.table(spec, now, [("A", "2026-10", 200, 0, 0, 0, 1, 0)])
    assert [c["label"] for c in page["columns"]] == ["Towar", "2026-11", "2026-12", "Wartość netto razem", "Marża razem", "Wcześniej", "Zmiana"]
    assert page["rows"] == [["A", 100, 300, 400, 60, 200, 100]], page["rows"]
    assert page["kpis"][0]["value"] == 400


def check_orders():
    today = dt.datetime(2026, 12, 28)
    day = lambda back: today - dt.timedelta(days=back)
    daily = lambda s, group, back, qty: (s, group, day(back), qty, qty * 2)
    raw = ([daily("A", "g", i, 1) for i in range(540)]                                  # codziennie sztuka
           + [daily("B", "g", i, 100 if i == 30 else 1) for i in range(540)]            # to samo i jeden hurt
           + [daily("C", "g", i, 1) for i in (3, 40)]                                   # za rzadko
           + [daily("X", "s", i, 10 if i > 300 and (i - 364) % 364 >= 357 else 1) for i in range(540)])  # tydzień po dzisiejszym dniu rok temu był mocny
    item = lambda s, qty, reserved=0: (s, s, "g", qty, reserved, 1, today, today, 5, "Dostawca")
    rows = {r[1][0]: r for r in orders.plan(raw, [item("A", 5, 2), item("B", 0), item("C", 0), item("X", 0)], today, 7)["rows"]}
    assert rows["A"] == ["Pewne", "A · A", "Dostawca", 3, 7.0, 4, 20, 8, "—"], rows["A"]
    assert rows["B"][5] <= 8 and "C" not in rows and rows["X"][5] >= 10 and rows["X"][8] == "sezon", rows
    goods = orders.prepare(raw, today)
    assert orders.expected(goods, 7, 7)["A"][0] == orders.expected(orders.prepare([r for r in raw if r[2] <= day(7)], today), 7, 7)["A"][0], "podgląda przyszłość"
    assert orders.accuracy({"A": goods["A"]}, 7) == 100


def check_trends():
    """Liczenie wykresów jest w przeglądarce, więc sprawdza je Node (gdy jest zainstalowany)."""
    if not shutil.which("node"):
        return print("wykresy: pominięte, brak Node")
    code = open(os.path.join(db.HERE, "static", "trends.js"), encoding="utf-8").read() + """
const same = (a, b) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(JSON.stringify(a) + ' != ' + JSON.stringify(b)); };
const days = new Map([['2025-03-01', [10, 4, 1]], ['2025-12-29', [500, 1, 1]], ['2026-01-05', [7, 1, 1]], ['2026-03-01', [20, 8, 2]], ['2026-03-02', [30, 9, 1]], ['2026-12-31', [999, 9, 9]]]);
const line = (o, ...at) => trendLine(days, '2026-12-28', {view: 'rok', step: 'miesiac', running: false, ...o}, ...at);
same(line({}, 2026, 0).sums[2], [50, 17, 3]);
same(line({}, 2026, 0).total, [57, 18, 4]);                                      // bez dokumentu z przyszłości
same(line({running: true}, 2026, 0).sums[11], [57, 18, 4]);
same(line({}, 2025, 0, trendSlot('rok', 'dzien', 11, 28)).total, [10, 4, 1]);    // te same dni rok wcześniej
const at = trendSlot('rok', 'dzien', 2, 1);                                      // 1 marca pod 1 marca, 29.02 puste
same([line({step: 'dzien'}, 2026, 0).sums[at], line({step: 'dzien'}, 2025, 0).sums[at], line({step: 'dzien'}, 2026, 0).sums[at - 1]], [[20, 8, 2], [10, 4, 1], null]);
same(line({view: 'miesiac'}, 2026, 1).sums.filter(x => x).length, 28);
same(trendOthers({view: 'miesiac', compare: 'poprzedni'}, 2026, 0, 2024), [[2025, 11]]);
const x = (measure, group = '') => ({measure, group});
same([trendRelation(x('netto'), x('netto')), trendRelation(x('marza'), x('marza')), trendRelation(x('netto'), x('zysk')), trendRelation(x('netto'), x('netto', 'g')), trendRelation(x('netto'), x('dokumenty'))], ['change', 'points', 'share', 'share', '']);
same([trendRelate('change', 90, 100), trendRelate('share', 200, 50), trendRelate('points', 34, 30), trendRelate('share', 0, 5), trendRelate('change', 1, null)], [-10, 25, 4, null, null]);
const at26 = {measure: 'netto', group: '', year: 2026, month: 0}, at25 = {...at26, year: 2025}, profit = {...at26, measure: 'zysk'};
same(trendOverlay([at26, profit], 1, 2021).map(x => [x.measure, x.year, x.slot, x.of]), [['netto', 2025, 2, 0], ['zysk', 2025, 3, 1]]);
same(trendOverlay([at26, at25], 1, 2021).map(x => [x.year, x.slot]), [[2024, 3]]);   // rok 2025 już jest na wykresie
same([trendOverlay([at26, profit], 6, 2021), trendOverlay([at26, profit], 0, 2021)], [[], []]);
same(trendOthers({view: 'rok', compare: 'lata'}, 2026, 0, 2024), [[2025, 0], [2024, 0]]);
"""
    path = os.path.join(TMP, "wykresy.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    done = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr


def check_exclude():
    exclude.PATH = os.path.join(TMP, "wykluczone.json")
    items = [{"id": 7, "active": True}, {"id": 8, "active": False}]
    sql = exclude.apply("SELECT 1 FROM dok__Dokument d JOIN nz__Finanse f ON 1=1 JOIN dok__Dokument /*wszystkie*/ d", items)
    assert sql.count("NOT IN (7)") == 2 and "8" not in sql and sql.count("IS NULL") == 2
    assert exclude.apply("FROM dok__Dokument d", items[1:]) == "FROM dok__Dokument d"
    assert exclude.clean([{"id": "7"}]) == {7: True}
    for bad in ({"id": 1}, [{"id": "1); DROP"}], [5], [{}]):
        try:
            exclude.clean(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    # każde zapytanie raportów musi dać się przefiltrować
    for module in (reports, query, builder, stock, settle, orders):
        text = open(module.__file__, encoding="utf-8").read()
        for table, alias in (("dok__Dokument", "d"), ("nz__Finanse", "f")):
            loose = [x for x in re.findall(rf"(?:FROM|JOIN) {table}(.{{0,20}})", text) if not re.match(rf" (/\*wszystkie\*/ )?{alias}\b", x)]
            assert not loose, (module.__name__, table, loose)


def database_client():
    if os.path.exists(db.config_path()):
        os.remove(db.config_path())
    real = db.load.__globals__["configparser"].ConfigParser(interpolation=None)
    assert real.read(REAL_CONFIG, encoding="utf-8-sig"), "brak config.ini z połączeniem do bazy"
    cp = db.load()
    cp.read_dict({s: dict(real[s]) for s in ("database", "sales", "purchases")})
    cp["app"]["password_hash"], cp["app"]["secret_key"] = "-", "test"
    db.save(cp)
    client = web.app.test_client()
    with client.session_transaction() as session:
        session["ok"] = True
    return client


def check_tiles_db(client):
    for m in query.MEASURES:
        for d in query.DIMENSIONS:
            r = client.post("/api/tile", json={"measure": m, "dimension": d, "from": "2026-12-01", "to": "2026-12-31"})
            assert r.status_code == 200, (m, d, r.json)
    for m in query.PURCHASE_MEASURES:
        for d in query.DIMENSIONS:
            r = client.post("/api/tile", json={"measure": m, "dimension": d, "from": "2026-11-01", "to": "2026-12-31"})
            assert r.status_code == 200, (m, d, r.json)
    for m in stock.REPORTS:
        r = client.post("/api/tile", json={"measure": m, "days": 90, "cover": 30, "limit": 5})
        assert r.status_code == 200 and r.json["rows"], (m, r.json)
        print(m, "pozycji:", r.json["count"], "razem:", r.json["total"])
    for m in settle.REPORTS:
        r = client.post("/api/tile", json={"measure": m, "limit": 5})
        assert r.status_code == 200 and r.json["rows"], (m, r.json)
        print(m, "pozycji:", r.json["count"], "razem:", r.json["total"], "|", r.json["note"])


def check_reports_db(client):
    for key in reports.CATALOG:
        began = time.monotonic()
        r = client.post("/api/report", json={"key": key, "from": "2026-12-01", "to": "2026-12-28", "compare": "prev"})
        assert r.status_code == 200, (key, r.json)
        print(f"{key}: {time.monotonic() - began:.1f}s, wierszy {len(r.json['rows'])} | {r.json['lead']}")
    got = client.get("/api/days").json
    month = sum(r[1] for r in got["days"] if r[0][:7] == got["today"][:7])
    hero = client.post("/api/overview", json={}).json["kpis"][0]["value"]
    assert abs(month - hero) < 0.05, (month, hero)
    row = client.post("/api/report", json={"key": "by_group", "from": "2026-11-01", "to": "2026-11-30"}).json["rows"][0]
    part = [r for r in client.get("/api/days", query_string={"group": row[0]}).json["days"] if r[0][:7] == "2026-11"]
    assert abs(sum(r[1] for r in part) - row[2]) < 0.2 and abs(sum(r[2] for r in part) - row[3]) < 0.2, row
    assert client.get("/api/days?group=nie-ma").status_code == 400
    print("wykresy: dni", len(got["days"]), "miesiąc zgodny z przeglądem")
    # towary grupy muszą dać tę samą sumę co wiersz grupy
    ask = {"from": "2026-12-01", "to": "2026-12-28"}
    spec = {"source": "sprzedaz", "rows": ["grupa"], "measures": ["netto"], "limit": 5000}
    for url, body, col in (("/api/report", {"key": "seasons"}, 2), ("/api/report", {"key": "by_group"}, 2),
                           ("/api/report", {"key": "rotation"}, 1), ("/api/custom", {"spec": spec}, 1)):
        whole = client.post(url, json={**body, **ask}).json
        assert whole["drill"]
        for row in [whole["rows"][0], *[r for r in whole["rows"][1:] if r[0] == "(bez grupy)"]]:
            part = client.post(url, json={**body, **ask, "group": row[0]}).json
            total = sum(r[col] for r in part["rows"])
            assert not part["drill"] and part["columns"][0]["label"] == "Towar" and abs(total - row[col]) < 1, (body, total, row[col])
            print("grupa:", body.get("key", "kreator"), len(part["rows"]), "towarów, suma zgodna")
    assert client.post("/api/report", json={"key": "seasons", "group": "nie ma", **ask}).status_code == 400
    assert client.post("/api/report", json={"key": "abc", "group": "x", **ask}).status_code == 400
    for cover in orders.HORIZONS:
        r = client.post("/api/report", json={"key": "order_plan", "from": "2026-12-01", "to": "2026-12-28", "cover": cover}).json
        print("zamówienie", cover, r["lead"], [(k["label"], k["value"]) for k in r["kpis"]])
    assert client.post("/api/report", json={"key": "order_plan", "from": "2026-12-01", "to": "2026-12-28", "cover": 9}).status_code == 400
    r = client.post("/api/overview", json={})
    for row in r.json["history"]["rows"]:
        print("rok |", row)
    dec = client.post("/api/tile", json={"measure": "netto", "dimension": "brak", "from": "2025-12-01", "to": "2025-12-28"}).json["rows"][0][1]
    year = [x for x in r.json["history"]["rows"] if x[0].startswith("2025")]
    assert not year or abs(year[0][1] - (dec or 0)) < 0.01, ("lata i kafelek", year, dec)
    assert r.status_code == 200, r.json
    print("przegląd |", r.json["lead"], "|", [t["value"] for t in r.json["todos"]])
    sales = client.post("/api/report", json={"key": "sales_time", "from": "2026-12-01", "to": "2026-12-31"}).json
    month = client.post("/api/tile", json={"measure": "netto", "dimension": "brak",
                                           "from": "2026-12-01", "to": "2026-12-31"}).json["rows"][0][1]
    assert abs(sales["kpis"][0]["value"] - month) < 0.01, ("raport i kafelek", sales["kpis"][0]["value"], month)


def check_exclude_db(client):
    ask = lambda: client.post("/api/tile", json={"measure": "netto", "dimension": "brak", "from": "2026-01-01", "to": "2026-12-28"}).json["rows"][0][1]
    exclude.save([])
    everything = ask()
    top = db.run("SELECT TOP 1 dok_PlatnikId FROM dok__Dokument WHERE dok_Typ = 11 AND dok_DataWyst >= '20260101' "
                 "AND dok_PlatnikId IS NOT NULL GROUP BY dok_PlatnikId ORDER BY COUNT(*) DESC", [])[0][0]
    saved = client.put("/api/excluded", json=[{"id": top}])
    assert saved.status_code == 200 and saved.json[0]["name"] and client.get("/api/excluded").json == saved.json
    without = ask()
    own = db.run(f"SELECT SUM(p.ob_WartNetto * ISNULL(p.ob_Znak, 1)) FROM {reports._JOIN} WHERE d.dok_Typ IN (21,2,6,11) "
                 "AND d.dok_Status <> 0 AND d.dok_PlatnikId = ? AND d.dok_DataWyst >= '20260101' AND d.dok_DataWyst < '20261229'", [top])[0][0]
    assert abs(everything - own - without) < 0.01 and own > 0, (everything, own, without)
    for key in reports.CATALOG:  # z filtrem działa każdy raport i nigdzie nie ma tej firmy
        r = client.post("/api/report", json={"key": key, "from": "2026-01-01", "to": "2026-12-28", "compare": "prev"})
        assert r.status_code == 200, (key, r.json)
        if key in ("customers", "lost", "receivables", "payables", "suppliers", "unbilled", "goods_in", "punctuality", "returns"):
            assert not [x for x in r.json["rows"] if saved.json[0]["name"] in [str(v).strip() for v in x]], key
    r = client.post("/api/custom", json={"spec": {"source": "sprzedaz", "rows": ["klient"], "measures": ["netto"]}, "from": "2026-01-01", "to": "2026-12-28"})
    assert abs(r.json["kpis"][0]["value"] - without) < 0.01
    assert client.post("/api/overview", json={}).status_code == 200
    client.put("/api/excluded", json=[{"id": top, "active": False}])
    assert abs(ask() - everything) < 0.01
    assert client.post("/api/contractors", json={"text": saved.json[0]["name"][:12]}).json
    exclude.save([])


def check_builder_db(client):
    for spec in ({"rows": ["towar"], "measures": ["netto", "zysk"]}, {"rows": ["grupa"], "measures": ["netto"], "across": "miesiac"},
                 {"rows": ["klient", "towar"], "measures": ["netto"], "client": "a"},
                 {"rows": ["dzien", "dokument", "typ"], "measures": ["netto", "rabat"]},
                 {"rows": ["sprzedawca"], "measures": ["netto", "srednia"], "compare": "year", "weekday": "2"},
                 {"rows": ["kwartal"], "measures": ["netto"], "across": "dzien_tyg", "group": "3", "product": "a"},
                 {"rows": ["rok"], "measures": ["netto"], "source": "zakupy"}):
        began = time.monotonic()
        r = client.post("/api/custom", json={"spec": {"source": "sprzedaz", **spec}, "from": "2026-12-01", "to": "2026-12-28"})
        assert r.status_code == 200, (spec, r.json)
        print(f"kreator {spec['rows']}: {time.monotonic() - began:.1f}s, wierszy {len(r.json['rows'])}")
    own = client.post("/api/custom", json={"spec": {"source": "sprzedaz", "rows": ["towar"], "measures": ["netto"], "limit": 5},
                                           "from": "2026-12-01", "to": "2026-12-28"}).json["kpis"][0]["value"]
    tile = client.post("/api/tile", json={"measure": "netto", "dimension": "brak", "from": "2026-12-01", "to": "2026-12-28"}).json["rows"][0][1]
    assert abs(own - tile) < 0.01, ("kreator i kafelek", own, tile)
    total = client.post("/api/tile", json={"measure": "netto", "dimension": "brak",
                                           "from": "2026-12-01", "to": "2026-12-31"}).json["rows"][0][1]
    days = client.post("/api/tile", json={"measure": "netto", "dimension": "dzien",
                                          "from": "2026-12-01", "to": "2026-12-31"}).json["rows"]
    assert abs(sum(v for _, v in days) - total) < 0.01
    print("OK: kreator zgodny z kafelkami, suma dni = suma miesiąca =", round(total, 2))


if __name__ == "__main__":
    check_offline()
    if "--baza" in sys.argv:
        parts = {"kafelki": check_tiles_db, "raporty": check_reports_db, "kreator": check_builder_db, "wykluczenia": check_exclude_db}
        for name in [a for a in sys.argv if a in parts] or parts:
            parts[name](database_client())
            print("OK baza:", name)
