"""Kafelki: własne raporty z Subiekta GT w przeglądarce. Uruchomienie: python app.py"""
import datetime as dt
import json
import os
import secrets
import sys
import threading
import time
import webbrowser

import pyodbc
from flask import Flask, jsonify, render_template, request
from flask.sessions import SecureCookieSessionInterface

import account
import builder
import db
import exclude
import orders
import query
import reports
import settle
import stock

LAYOUT_PATH = os.path.join(db.HERE, "pulpit.json")
SAVED_PATH = os.path.join(db.HERE, "moje_raporty.json")
GROUPS_PATH = os.path.join(db.HERE, "grupy.json")  # własne nazwy grup towarów; w Subiekcie bywają to same numery

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=100_000, SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_NAME="kafelki",
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(days=30))
app.register_blueprint(account.bp)


class Sessions(SecureCookieSessionInterface):
    def get_signing_serializer(self, app):
        app.secret_key = db.load()["app"].get("secret_key") or _temporary_key
        return super().get_signing_serializer(app)


_temporary_key = secrets.token_hex(32)
app.session_interface = Sessions()
app.before_request(account.guard)
app.jinja_env.policies["json.dumps_kwargs"] = {"sort_keys": False}  # menu i listy miar w kolejności z kodu
app.json.sort_keys = False  # to samo dla odpowiedzi API (lista pól w kreatorze)


def doc_types(section):
    return [int(t) for t in db.load()[section]["doc_types"].split(",") if t.strip().isdigit()]


def number(value, default, low, high):
    try:
        return max(low, min(int(value or default), high))
    except (TypeError, ValueError):
        raise ValueError("Podaj liczbę.")


_cache, _lock = {}, threading.Lock()


def cached(sql, params):
    """Wynik pamiętany minutę: kilka kafelków korzysta z jednego zapytania. Bez wykluczonych firm."""
    sql = exclude.apply(sql)
    key = (db.load()["database"].get("database"), sql, tuple(params))
    with _lock:
        now = time.monotonic()
        for old in [k for k, v in _cache.items() if now - v[0] > 60]:
            del _cache[old]
        if key not in _cache:
            _cache[key] = (now, db.run(sql, params))
        return _cache[key][1]


def today_midnight():
    return dt.datetime.combine(dt.date.today(), dt.time())


ALL_MEASURES = {**query.MEASURES, **query.PURCHASE_MEASURES}
REPORTS = {**stock.REPORTS, **settle.REPORTS}


def clean_layout(data):
    """Przyjmuje z przeglądarki tylko znane pola kafelków."""
    if not isinstance(data, list) or len(data) > 40:
        raise ValueError("Pulpit może mieć najwyżej 40 kafelków.")
    out = []
    for t in data:
        if not isinstance(t, dict) or t.get("measure") not in {**ALL_MEASURES, **REPORTS} \
                or t.get("dimension") not in query.DIMENSIONS or t.get("view") not in query.VIEWS:
            raise ValueError("Nieprawidłowy kafelek.")
        try:
            out.append({
                "title": str(t.get("title") or "")[:80],
                "measure": t["measure"], "dimension": t["dimension"], "view": t["view"],
                "text": str(t.get("text") or "")[:100],
                "below_cost": bool(t.get("below_cost")), "ascending": bool(t.get("ascending")),
                "limit": max(1, min(int(t.get("limit") or 20), query.MAX_LIMIT)),
                "days": number(t.get("days"), 90, 1, 3650), "cover": number(t.get("cover"), 30, 1, 365),
                "w": max(1, min(int(t.get("w") or 4), 12)), "h": max(2, min(int(t.get("h") or 4), 12)),
            })
        except (TypeError, ValueError):
            raise ValueError("Nieprawidłowy kafelek.")
    return out


@app.errorhandler(ValueError)
def bad_request(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(pyodbc.Error)
def db_error(e):
    app.logger.error("Błąd bazy: %s", e)
    return jsonify(error="Błąd bazy danych. Szczegóły w oknie programu."), 500


@app.get("/")
def index():
    meta = {
        "measures": {
            **{k: {"label": v[0], "unit": v[1], "group": "Sprzedaż"} for k, v in query.MEASURES.items()},
            **{k: {"label": v[0], "unit": v[1], "group": "Zakupy"} for k, v in query.PURCHASE_MEASURES.items()},
            **{k: {"label": v[0], "unit": v[2][v[3]][1], "group": "Magazyn (stan na dziś)", "report": "magazyn"}
               for k, v in stock.REPORTS.items()},
            **{k: {"label": v[0], "unit": v[2][v[3]][1], "group": "Rozrachunki (stan na dziś)", "report": "rozrachunki"}
               for k, v in settle.REPORTS.items()},
        },
        "dimensions": {k: {"label": v[0], "time": v[4]} for k, v in query.DIMENSIONS.items()},
        "views": query.VIEWS,
    }
    catalog = {k: dict(zip(("section", "name", "question", "icon", "data", "period"), v)) for k, v in reports.CATALOG.items()}
    return render_template("index.html", meta=meta, catalog=catalog, local=account.is_local() and not account.who(), who=account.who())


def group_names():
    if not os.path.exists(GROUPS_PATH):
        return {}
    with open(GROUPS_PATH, encoding="utf-8") as f:
        return json.load(f)


def group_label(name, names):
    """'3' -> 'Artykuły domowe (3)'; numer zostaje, żeby dało się znaleźć grupę w Subiekcie."""
    if names.get(name):
        return f"{names[name]} ({name})"
    return f"Grupa {name}" if str(name).isdigit() else name


def named(rows, column):
    """Kopia wierszy z nazwami grup (oryginały siedzą w pamięci podręcznej)."""
    names = group_names()
    return [[*r[:column], group_label(r[column], names), *r[column + 1:]] for r in rows]


def raw_groups():
    return ["(bez grupy)", *(r[0] for r in cached("SELECT grt_Nazwa FROM sl_GrupaTw ORDER BY grt_Nazwa", []))]


def raw_group(label):
    """Nazwa z ekranu -> nazwa w Subiekcie, np. 'Artykuły domowe (3)' -> '3'."""
    names = group_names()
    for name in raw_groups():
        if group_label(name, names) == label:
            return name
    raise ValueError("Nie ma już takiej grupy towarów. Wróć do listy grup.")


@app.post("/api/tile")
def tile():
    body = request.get_json(silent=True) or {}
    key = body.get("measure")
    if key in REPORTS:
        today = today_midnight()
        text, limit = str(body.get("text") or "")[:100], number(body.get("limit"), 200, 1, query.MAX_LIMIT)
        if key in settle.REPORTS:
            return jsonify(settle.report(key, cached(settle.SQL, []), today, text, limit))
        days = number(body.get("days"), 90, 1, 3650)
        rows = cached(*stock.snapshot_sql(today - dt.timedelta(days=days), doc_types("sales"), doc_types("purchases")))
        rows = named(rows, stock.FIELDS.index("grupa"))
        return jsonify(stock.report(key, rows, today, days, number(body.get("cover"), 30, 1, 365), text, limit))
    sql, params = query.build(body, body.get("from"), body.get("to"), doc_types("sales"), doc_types("purchases"))
    rows = db.run(exclude.apply(sql), params)
    dim = body.get("dimension")
    if dim == "brak":
        rows = [["", rows[0][0] or 0]]
    elif query.DIMENSIONS[dim][4]:
        rows.reverse()  # z bazy od najnowszych, na ekranie od najstarszych
    if dim == "grupa":
        rows = named(rows, 0)
    return jsonify(rows=rows)


def report_data(need, p, today):
    sales, buying = doc_types("sales"), doc_types("purchases")
    if need == "docs":
        return cached(*reports.docs_sql(p["prev_start"], p["end"], sales))
    if need == "products":
        return named(cached(*reports.products_sql(p["start"], p["end"], sales)), 2)
    if need == "pairs":
        return cached(*reports.pairs_sql(p["start"], p["end"], sales))
    if need == "customers":
        return cached(*reports.customers_sql(today, sales))
    if need == "prices":
        return cached(*reports.prices_sql(today - dt.timedelta(days=90), buying))
    if need == "discounts":
        return cached(*reports.discounts_sql(p["start"], p["end"], sales))
    if need == "returns":
        return cached(*reports.returns_sql(p["start"], p["end"]))
    if need == "unbilled":
        return cached(*reports.unbilled_sql(p["start"], p["end"]))
    if need == "goods_in":
        return cached(*reports.unbilled_sql(p["start"], p["end"], 10))
    if need == "orders":
        return cached(*orders.history_sql(today, sales)), report_data("snapshot", p, today)
    if need == "yearly":
        return cached(*reports.yearly_goods_sql(today, sales)), report_data("snapshot", p, today)
    if need == "newcomers":
        return cached(*reports.newcomers_sql(today - dt.timedelta(days=120), sales, buying))
    if need == "seasons" and p.get("group"):
        return cached(*reports.group_seasons_sql(today, sales, raw_group(p["group"])))
    if need == "seasons":
        return named(cached(*reports.seasons_sql(today, sales)), 0)
    if need == "hours":
        return cached(*reports.hours_sql(p["start"], p["end"], sales))
    if need == "documents":
        return cached(*reports.documents_sql(p["start"], p["end"], sales))
    if need == "punctuality":
        return cached(*reports.punctuality_sql(today - dt.timedelta(days=730)))
    if need == "places":
        return cached(*reports.places_sql(today, sales))
    if need == "losses":
        return cached(*reports.losses_sql(today - dt.timedelta(days=365)))
    if need == "cash":
        return cached(*reports.cash_sql(today))
    if need == "suppliers":
        return cached(*reports.suppliers_sql(p["prev_start"], p["end"], buying))
    if need == "cards":
        return report_data("snapshot", p, today), cached(reports.CARDS_SQL, [])
    if need == "months":
        return cached(*reports.months_sql(today, sales))
    if need == "assortment":
        start, end = today - dt.timedelta(days=89), today + dt.timedelta(days=1)
        year = dt.timedelta(days=364)
        return (named(cached(*reports.products_sql(start, end, sales)), 2), cached(*reports.products_sql(start - year, end - year, sales)),
                report_data("snapshot", p, today))
    if need == "settle":
        return cached(settle.SQL, [])
    return named(cached(*stock.snapshot_sql(today - dt.timedelta(days=90), sales, buying)), stock.FIELDS.index("grupa"))


@app.post("/api/report")
def report():
    body = request.get_json(silent=True) or {}
    key = body.get("key")
    if key not in reports.CATALOG:
        raise ValueError("Nie ma takiego raportu.")
    today = today_midnight()
    p = reports.periods(query.parse_date(body.get("from")), query.parse_date(body.get("to")), body.get("compare"))
    p["cover"] = number(body.get("cover"), 7, 1, 30)
    if p["cover"] not in orders.HORIZONS:
        raise ValueError("Zamówienie można policzyć na 7, 14 albo 30 dni.")
    p["group"] = str(body.get("group") or "")[:200]
    if p["group"]:
        if key not in reports.GROUPED:
            raise ValueError("Ten raport nie ma podziału na grupy.")
        raw_group(p["group"])  # literówka w adresie ma dać komunikat, nie pustą listę
    result = reports.build(key, report_data(reports.CATALOG[key][4], p, today), today, p)
    result["drill"] = key in reports.GROUPED and not p["group"]
    skipped = sum(1 for x in exclude.load() if x["active"])
    if key == "order_plan" and skipped:
        result["note"] = ("Nie liczymy towaru, który wydajesz wykluczonym firmom. Jeśli zamawiasz także dla nich, "
                          "odznacz je na chwilę w „Wykluczone firmy”. " + result["note"]).strip()
    if reports.CATALOG[key][5]:
        day = lambda d: d.strftime("%d.%m.%Y")
        result["period"] = f"{day(p['start'])} – {day(p['end'] - dt.timedelta(days=1))}"
        if key in ("sales_time", "sellers", "suppliers"):
            result["period"] += f", porównanie z {day(p['prev_start'])} – {day(p['prev_end'] - dt.timedelta(days=1))}"
    return jsonify(result)


@app.get("/api/days")
def days():
    today = today_midnight()
    group, names = request.args.get("group", ""), group_names()
    rows = cached(*(reports.group_days_sql(today, doc_types("sales"), raw_group(group)) if group
                    else reports.days_sql(today, doc_types("sales"))))
    return jsonify(today=today.strftime("%Y-%m-%d"), groups=sorted(group_label(g, names) for g in raw_groups()), days=[[d.strftime("%Y-%m-%d"), round(n, 2), round(z, 2), c] for d, n, z, c in rows])


@app.post("/api/overview")
def overview():
    today = today_midnight()
    start = today.replace(day=1)
    p = reports.periods(start, today, "prev")
    return jsonify(reports.overview(report_data("docs", p, today), report_data("snapshot", p, today),
                                    report_data("settle", p, today),
                                    cached(*reports.years_sql(today, doc_types("sales"))),
                                    report_data("assortment", p, today), today))


@app.get("/api/groups")
def get_groups():
    """Grupy z towarami, które najlepiej się w nich sprzedają (podpowiedź, co to za grupa)."""
    today = today_midnight()
    rows = cached(*stock.snapshot_sql(today - dt.timedelta(days=90), doc_types("sales"), doc_types("purchases")))
    groups = {}
    for r in rows:
        item = dict(zip(stock.FIELDS, r))
        groups.setdefault(item["grupa"], []).append((float(item["sprzedane"]), item["nazwa"]))
    names = group_names()
    return jsonify([{"group": g, "name": names.get(g, ""), "examples": ", ".join(n for _, n in sorted(v, reverse=True)[:4])}
                    for g, v in sorted(groups.items(), key=lambda x: (len(x[0]), x[0]))])


@app.put("/api/groups")
def put_groups():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or len(body) > 1000:
        raise ValueError("Niepoprawna lista grup.")
    names = {str(k)[:100]: str(v).strip()[:60] for k, v in body.items() if str(v).strip()}
    tmp = GROUPS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(names, f, ensure_ascii=False, indent=1)
    os.replace(tmp, GROUPS_PATH)
    return jsonify(ok=True)


CONTRACTOR_SQL = """SELECT TOP 30 k.kh_Id, a.adr_Nazwa, a.adr_NIP, a.adr_Miejscowosc
                    FROM kh__Kontrahent k JOIN adr__Ewid a ON a.adr_IdObiektu = k.kh_Id AND a.adr_TypAdresu = 1"""


@app.post("/api/contractors")
def contractors():
    """Szukanie firm do wykluczenia po nazwie, NIP albo miejscowości."""
    text = str((request.get_json(silent=True) or {}).get("text") or "").strip()[:80]
    if len(text) < 2:
        return jsonify([])
    like = builder._like(text)
    rows = db.run(f"{CONTRACTOR_SQL} WHERE a.adr_Nazwa LIKE ? OR REPLACE(a.adr_NIP, '-', '') LIKE ? OR a.adr_Miejscowosc LIKE ? "
                  "ORDER BY a.adr_Nazwa", [like, like.replace("-", ""), like])
    return jsonify([{"id": i, "name": (n or "").strip(), "nip": nip or "", "city": (c or "").strip()} for i, n, nip, c in rows])


@app.get("/api/excluded")
def get_excluded():
    return jsonify(exclude.load())


@app.put("/api/excluded")
def put_excluded():
    wanted = exclude.clean(request.get_json(silent=True))
    names = {}
    if wanted:  # nazwy bierzemy z Subiekta, nie z przeglądarki
        names = {r[0]: r for r in db.run(CONTRACTOR_SQL.replace("TOP 30 ", "") + f" WHERE k.kh_Id IN ({','.join('?' * len(wanted))})", [*wanted])}
    items = [{"id": i, "name": (names[i][1] or "").strip(), "nip": names[i][2] or "", "city": (names[i][3] or "").strip(), "active": on}
             for i, on in wanted.items() if i in names]
    exclude.save(items)
    return jsonify(items)


@app.get("/api/builder/options")
def builder_options():
    sales = doc_types("sales")
    sellers = cached(f"SELECT DISTINCT dok_Wystawil FROM dok__Dokument WHERE dok_Typ IN ({','.join('?' * len(sales))}) "
                     "AND dok_Wystawil <> '' AND dok_DataWyst >= ? ORDER BY 1", [*sales, today_midnight() - dt.timedelta(days=730)])
    names = group_names()
    groups = cached("SELECT grt_Nazwa FROM sl_GrupaTw ORDER BY grt_Id", [])
    return jsonify(dimensions={k: v[0] for k, v in builder.DIMENSIONS.items()}, across=builder.ACROSS,
                   measures={k: {"label": v[0], "buying": v[3]} for k, v in builder.MEASURES.items()},
                   groups=[[g[0], group_label(g[0], names)] for g in groups], sellers=[s[0] for s in sellers])


@app.post("/api/custom")
def custom():
    body = request.get_json(silent=True) or {}
    spec = builder.clean(body.get("spec"))
    drill = spec["rows"] == ["grupa"]
    if body.get("group") and drill:
        spec.update(rows=["towar"], group=raw_group(str(body["group"])[:200]))
        drill = False
    start = query.parse_date(body.get("from"))
    end = query.parse_date(body.get("to")) + dt.timedelta(days=1)
    if start >= end:
        raise ValueError("Data 'od' musi być nie późniejsza niż 'do'.")
    types = doc_types("sales" if spec["source"] == "sprzedaz" else "purchases")

    def rows(a, b):
        text, params = builder.sql(spec, a, b, types)
        out = db.run(exclude.apply(text), params)
        for i, dim in enumerate(spec["rows"]):
            if dim == "grupa":
                out = named(out, i)
        return out

    before = rows(*builder.previous(start, end, spec["compare"])) if spec["compare"] else None
    return jsonify({**builder.table(spec, rows(start, end), before), "drill": drill})


@app.get("/api/saved")
def get_saved():
    if not os.path.exists(SAVED_PATH):
        return jsonify([])
    with open(SAVED_PATH, encoding="utf-8") as f:
        return jsonify(json.load(f))


@app.put("/api/saved")
def put_saved():
    body = request.get_json(silent=True)
    if not isinstance(body, list) or len(body) > 40:
        raise ValueError("Można zapisać najwyżej 40 własnych raportów.")
    specs = [builder.clean(s) for s in body]
    if any(not s["name"] for s in specs):
        raise ValueError("Raport musi mieć nazwę.")
    tmp = SAVED_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(specs, f, ensure_ascii=False, indent=1)
    os.replace(tmp, SAVED_PATH)
    return jsonify(ok=True)


@app.get("/api/layout")
def get_layout():
    if not os.path.exists(LAYOUT_PATH):
        return jsonify(None)
    with open(LAYOUT_PATH, encoding="utf-8") as f:
        return jsonify(json.load(f))


@app.put("/api/layout")
def put_layout():
    tiles = clean_layout(request.get_json(silent=True))
    tmp = LAYOUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(tiles, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LAYOUT_PATH)
    return jsonify(ok=True)


def main():
    cp = db.load()
    port = cp["app"].getint("port", fallback=8090)
    # sieć lokalna tylko po ustawieniu hasła
    lan = cp["app"].get("lan") == "yes" and bool(cp["app"].get("password_hash"))
    if "--no-browser" not in sys.argv:
        threading.Timer(1, webbrowser.open, [f"http://127.0.0.1:{port}"]).start()
    # shortcut: serwer wbudowany we Flask i HTTP bez szyfrowania; dość dla kilku osób w sieci firmowej,
    # przy wystawieniu poza nią potrzebny HTTPS i serwer produkcyjny
    app.run(host="0.0.0.0" if lan else "127.0.0.1", port=port, debug=False)


if __name__ == "__main__":
    main()
