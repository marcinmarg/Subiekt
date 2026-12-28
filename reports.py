"""Gotowe raporty. Każdy odpowiada na jedno pytanie właściciela: zdanie z wnioskiem, liczby, wykres, lista, co zrobić.

Zapytania SQL są na górze, reszta to czyste funkcje w Pythonie (testowane bez bazy).
"""
import datetime as dt
import math

import settle
import stock

_JOIN = "dok__Dokument d JOIN dok_Pozycja p ON COALESCE(p.ob_DokHanId, p.ob_DokMagId) = d.dok_Id"
_SIGN = "ISNULL(p.ob_Znak, 1)"


def _marks(values):
    if not values:
        raise ValueError("Ustaw typy dokumentów sprzedaży i zakupu w Ustawieniach.")
    return ",".join("?" * len(values))


# ---------- zapytania ----------

def docs_sql(start, end, types):
    """Jeden wiersz na dokument sprzedaży: data, sprzedawca, klient, netto, koszt."""
    return f"""SELECT d.dok_Id AS id, d.dok_DataWyst AS data, d.dok_Wystawil AS sprzedawca, d.dok_PlatnikId AS klient,
                      SUM(p.ob_WartNetto * {_SIGN}) AS netto, SUM(ISNULL(p.ob_WartMag, 0) * {_SIGN}) AS koszt
               FROM {_JOIN}
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
               GROUP BY d.dok_Id, d.dok_DataWyst, d.dok_Wystawil, d.dok_PlatnikId""", [*types, start, end]


def days_sql(today, types):
    """Sumy dzienne z tego roku i pięciu poprzednich, do wykresów i porównań."""
    docs, params = docs_sql(dt.datetime(today.year - 5, 1, 1), today + dt.timedelta(days=1), types)
    return f"""WITH dok AS ({docs})
               SELECT CAST(data AS date), SUM(netto), SUM(netto - koszt), COUNT(*) FROM dok GROUP BY CAST(data AS date) ORDER BY 1""", params


def group_days_sql(today, types, group):
    """To samo dla jednej grupy; transakcje to dokumenty, na których był towar z tej grupy."""
    return f"""SELECT CAST(d.dok_DataWyst AS date), SUM(p.ob_WartNetto * {_SIGN}),
                      SUM((p.ob_WartNetto - ISNULL(p.ob_WartMag, 0)) * {_SIGN}), COUNT(DISTINCT d.dok_Id)
               FROM {_JOIN} LEFT JOIN tw__Towar t ON t.tw_Id = p.ob_TowId LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
                 AND ISNULL(g.grt_Nazwa, '(bez grupy)') = ?
               GROUP BY CAST(d.dok_DataWyst AS date) ORDER BY 1""", [
        *types, dt.datetime(today.year - 5, 1, 1), today + dt.timedelta(days=1), group]


def products_sql(start, end, types):
    """Sprzedaż według towaru w okresie, z częścią sprzedaną poniżej kosztu."""
    below = f"{_SIGN} = 1 AND p.ob_WartMag > 0 AND p.ob_WartNetto < p.ob_WartMag"
    return f"""SELECT ISNULL(t.tw_Symbol, '—'), ISNULL(t.tw_Nazwa, '(usługi i pozycje jednorazowe)'), ISNULL(g.grt_Nazwa, '(bez grupy)'),
                      SUM(p.ob_Ilosc * {_SIGN}), SUM(p.ob_WartNetto * {_SIGN}),
                      SUM(ISNULL(p.ob_WartMag, 0) * {_SIGN}),
                      SUM(CASE WHEN {below} THEN p.ob_WartMag - p.ob_WartNetto ELSE 0 END)
               FROM {_JOIN} LEFT JOIN tw__Towar t ON t.tw_Id = p.ob_TowId
               LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
               GROUP BY t.tw_Id, t.tw_Symbol, t.tw_Nazwa, g.grt_Nazwa""", [*types, start, end]


def customers_sql(today, types):
    """Historia zakupów każdego klienta z nazwą (paragony bez nabywcy odpadają).

    Kwoty liczone z pozycji, tak jak sprzedaż: WZ podpięte pod fakturę nie liczy się drugi raz.
    """
    year, two = today - dt.timedelta(days=365), today - dt.timedelta(days=730)
    docs, params = docs_sql(dt.datetime(2000, 1, 1), today + dt.timedelta(days=1), types)
    return f"""WITH dok AS ({docs})
               SELECT MAX(a.adr_Nazwa), MIN(k.data), MAX(k.data), COUNT(*),
                      SUM(CASE WHEN k.data >= ? THEN 1 ELSE 0 END),
                      SUM(CASE WHEN k.data >= ? THEN k.netto ELSE 0 END),
                      SUM(CASE WHEN k.data >= ? AND k.data < ? THEN k.netto ELSE 0 END)
               FROM dok k JOIN adr__Ewid a ON a.adr_IdObiektu = k.klient AND a.adr_TypAdresu = 1
               GROUP BY k.klient""", [*params, year, year, two, year]


def years_sql(today, types):
    """Sprzedaż rok po roku: ten miesiąc (do dziś i cały) oraz cały rok (do dziś i cały)."""
    same_month = "MONTH(d.dok_DataWyst) = ?"
    so_far = f"(MONTH(d.dok_DataWyst) < ? OR ({same_month} AND DAY(d.dok_DataWyst) <= ?))"
    net = f"p.ob_WartNetto * {_SIGN}"
    m, day = today.month, today.day
    return f"""SELECT YEAR(d.dok_DataWyst), MIN(d.dok_DataWyst),
                      SUM(CASE WHEN {same_month} AND DAY(d.dok_DataWyst) <= ? THEN {net} ELSE 0 END),
                      SUM(CASE WHEN {same_month} THEN {net} ELSE 0 END),
                      SUM(CASE WHEN {so_far} THEN {net} ELSE 0 END),
                      SUM({net})
               FROM {_JOIN}
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst < ?
               GROUP BY YEAR(d.dok_DataWyst)
               ORDER BY 1""", [m, day, m, m, m, day, *types, today + dt.timedelta(days=1)]


def months_sql(today, types, months=6):
    """Sprzedaż każdego towaru w kolejnych miesiącach (ostatnie `months` i bieżący)."""
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    start = dt.datetime(year, month + 1, 1)
    return f"""SELECT t.tw_Symbol, t.tw_Nazwa, YEAR(d.dok_DataWyst), MONTH(d.dok_DataWyst),
                      SUM(p.ob_Ilosc * {_SIGN}), SUM(p.ob_WartNetto * {_SIGN})
               FROM {_JOIN} JOIN tw__Towar t ON t.tw_Id = p.ob_TowId
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
                 AND t.tw_Rodzaj = 1
               GROUP BY t.tw_Symbol, t.tw_Nazwa, YEAR(d.dok_DataWyst), MONTH(d.dok_DataWyst)""", [*types, start, today + dt.timedelta(days=1)]


def pairs_sql(start, end, types):
    return f"""WITH poz AS (
                   SELECT DISTINCT d.dok_Id AS dok, p.ob_TowId AS tow FROM {_JOIN}
                   WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0
                     AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ? AND {_SIGN} = 1)
               SELECT TOP 50 ta.tw_Nazwa, tb.tw_Nazwa, x.razem,
                      (SELECT COUNT(*) FROM poz WHERE poz.tow = x.a), (SELECT COUNT(*) FROM poz WHERE poz.tow = x.b)
               FROM (SELECT a.tow AS a, b.tow AS b, COUNT(*) AS razem
                     FROM poz a JOIN poz b ON b.dok = a.dok AND b.tow > a.tow
                     GROUP BY a.tow, b.tow HAVING COUNT(*) >= 3) x
               JOIN tw__Towar ta ON ta.tw_Id = x.a JOIN tw__Towar tb ON tb.tw_Id = x.b
               ORDER BY x.razem DESC""", [*types, start, end]


def prices_sql(since, types):
    """Ostatnia i poprzednia cena zakupu towarów kupionych od daty `since`."""
    return f"""WITH z AS (
                   SELECT p.ob_TowId AS tow, d.dok_DataWyst AS data, d.dok_PlatnikId AS dostawca,
                          p.ob_WartNetto / p.ob_IloscMag AS cena, p.ob_IloscMag AS ilosc,
                          ROW_NUMBER() OVER (PARTITION BY p.ob_TowId ORDER BY d.dok_DataWyst DESC, d.dok_Id DESC) AS nr
                   FROM {_JOIN}
                   WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND p.ob_IloscMag > 0
                     AND p.ob_WartNetto > 0 AND {_SIGN} = 1)
               SELECT t.tw_Symbol, t.tw_Nazwa,
                      (SELECT TOP 1 adr_Nazwa FROM adr__Ewid WHERE adr_IdObiektu = n.dostawca AND adr_TypAdresu = 1),
                      s.cena, n.cena, n.ilosc, n.data
               FROM z n JOIN z s ON s.tow = n.tow AND s.nr = 2 JOIN tw__Towar t ON t.tw_Id = n.tow
               WHERE n.nr = 1 AND n.data >= ? AND t.tw_Rodzaj = 1""", [*types, since]


def discounts_sql(start, end, types):
    disc = (f"CASE WHEN p.ob_Rabat > 0 AND p.ob_Rabat < 100 THEN p.ob_Ilosc * {_SIGN} "
            "* (p.ob_CenaNetto / (1 - p.ob_Rabat / 100.0) - p.ob_CenaNetto) ELSE 0 END")
    return f"""SELECT d.dok_Wystawil, ISNULL(t.tw_Symbol + ' · ' + t.tw_Nazwa, '(usługi i pozycje jednorazowe)'),
                      SUM(p.ob_WartNetto * {_SIGN}), SUM({disc})
               FROM {_JOIN} LEFT JOIN tw__Towar t ON t.tw_Id = p.ob_TowId
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
               GROUP BY d.dok_Wystawil, t.tw_Symbol, t.tw_Nazwa""", [*types, start, end]


_WHO = "(SELECT TOP 1 adr_Nazwa FROM adr__Ewid WHERE adr_IdObiektu = d.dok_PlatnikId AND adr_TypAdresu = 1)"


def returns_sql(start, end):
    """Korekty sprzedaży (6) i zwroty detaliczne (14)."""
    return f"""SELECT d.dok_NrPelny, d.dok_DataWyst, d.dok_Typ, d.dok_Wystawil, {_WHO}, d.dok_WartNetto
               FROM dok__Dokument d
               WHERE d.dok_Typ IN (6, 14) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?""", [start, end]


def unbilled_sql(start, end, typ=11):
    """Wydania WZ (11) albo przyjęcia PZ (10), do których nie ma faktury ani paragonu."""
    return f"""SELECT d.dok_NrPelny, d.dok_DataWyst, d.dok_Wystawil, {_WHO}, d.dok_WartNetto
               FROM dok__Dokument d
               WHERE d.dok_Typ = ? AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
                 AND NOT EXISTS (SELECT 1 FROM dok_Pozycja p WHERE p.ob_DokMagId = d.dok_Id AND p.ob_DokHanId IS NOT NULL)""", [typ, start, end]


def suppliers_sql(start, end, types):
    """Zakupy u dostawców: jeden wiersz na dokument."""
    return f"""SELECT {_WHO}, d.dok_DataWyst, x.netto
               FROM (SELECT d.dok_Id AS id, SUM(p.ob_WartNetto * {_SIGN}) AS netto FROM {_JOIN}
                     WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
                     GROUP BY d.dok_Id) x JOIN dok__Dokument d ON d.dok_Id = x.id""", [*types, start, end]


CARDS_SQL = """SELECT t.tw_Symbol, c.tc_CenaNetto1, t.tw_PodstKodKresk, t.tw_StanMin
               FROM tw__Towar t LEFT JOIN tw_Cena c ON c.tc_IdTowar = t.tw_Id
               WHERE t.tw_Rodzaj = 1"""


# ---------- pomocnicze ----------

def pl(value, unit="zł"):
    """1234.5 -> '1 235 zł' (do zdań, bez groszy). Twarde spacje, żeby liczba się nie łamała."""
    if unit == "%":
        return f"{value:.1f}%".replace(".", ",")
    return f"{value:,.0f} {unit}".strip().replace(",", " ").replace(" ", "\xa0")


def plural(n, one, few, many):
    """1 towar, 2 towary, 5 towarów."""
    word = one if n == 1 else few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many
    return f"{n}\xa0{word}"


def change(now, before):
    return None if not before else round((now - before) * 100 / abs(before), 1)


def trend(now, before):
    d = change(now, before)
    if d is None:
        return "brak danych do porównania"
    if abs(d) < 1:
        return "prawie tyle samo co wcześniej"
    return f"o {pl(abs(d), '%')} {'więcej' if d > 0 else 'mniej'} niż wcześniej"


def kpi(label, value, unit, help_text, before=None, good="up"):
    out = {"label": label, "value": round(value, 2), "unit": unit, "help": help_text}
    if before is not None:
        out["delta"], out["good"] = change(value, before), good
    return out


def cols(*spec):
    return [{"label": label, "unit": unit} for label, unit in spec]


def chart(kind, labels, unit, *series):
    return {"kind": kind, "labels": labels, "unit": unit,
            "series": [{"label": label, "values": [round(v, 2) for v in values]} for label, values in series]}


def page(lead, kpis, columns, rows, todo, chart_=None, note="", how=""):
    return {"lead": lead, "kpis": kpis, "chart": chart_, "columns": columns, "rows": rows, "todo": todo, "note": note,
            "how": how}


def _totals(docs):
    net = sum(float(r[4] or 0) for r in docs)
    cost = sum(float(r[5] or 0) for r in docs)
    n = len(docs)
    return {"net": net, "profit": net - cost, "docs": n,
            "margin": (net - cost) * 100 / net if net else 0, "basket": net / n if n else 0}


def _split(rows, date_at, p):
    """Dzieli wiersze na okres bieżący i porównawczy."""
    now = [r for r in rows if p["start"] <= r[date_at] < p["end"]]
    before = [r for r in rows if p["prev_start"] <= r[date_at] < p["prev_end"]]
    return now, before


def periods(date_from, date_to, compare):
    """date_to włącznie. compare: 'prev' (tak samo długi okres tuż przed) albo 'year' (rok wcześniej)."""
    start, end = date_from, date_to + dt.timedelta(days=1)
    if start >= end:
        raise ValueError("Data 'od' musi być nie późniejsza niż 'do'.")
    last_month = (start.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    if compare != "year" and start.day == 1 and (date_to.year, date_to.month) == (start.year, start.month):
        # początek miesiąca porównujemy z tymi samymi dniami poprzedniego, pełny miesiąc z pełnym
        full = (end.month != start.month)
        prev_end = start if full else min(last_month + (end - start), start)
        return {"start": start, "end": end, "prev_start": last_month, "prev_end": prev_end}
    back = dt.timedelta(days=364) if compare == "year" else end - start  # 364: te same dni tygodnia
    return {"start": start, "end": end, "prev_start": start - back, "prev_end": end - back}


def month_note(p):
    """Ostrzeżenie przy porównaniu niepełnego miesiąca: faktury zbiorcze bywają na koniec."""
    if p["start"].day == 1 and p["end"].day != 1:
        return "Miesiąc jeszcze trwa. Faktury zbiorcze wystawiane na koniec miesiąca mogą mocno zmienić to porównanie."
    return ""


# ---------- sprzedaż ----------

WEEK = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]


def sales_time(docs, p):
    now, before = _split(docs, 1, p)
    a, b = _totals(now), _totals(before)
    days = (p["end"] - p["start"]).days
    by_month = days > 62
    key = (lambda d: d.strftime("%Y-%m")) if by_month else (lambda d: d.strftime("%d.%m"))
    labels = list(dict.fromkeys(key(p["start"] + dt.timedelta(days=i)) for i in range(days)))
    values, earlier, count = ({k: 0.0 for k in labels} for _ in range(3))
    shift = p["start"] - p["prev_start"]
    for r in now:
        values[key(r[1])] += float(r[4] or 0)
        count[key(r[1])] += 1
    for r in before:  # przesuwamy okres porównawczy na tę samą oś
        k = key(r[1] + shift)
        if k in earlier:
            earlier[k] += float(r[4] or 0)
    rows = [[k, int(count[k]), round(values[k], 2), round(earlier[k], 2)] for k in labels if values[k] or earlier[k]]
    return page(
        f"Sprzedaż netto: {pl(a['net'])}, {trend(a['net'], b['net'])}. Zysk na tym: {pl(a['profit'])}.",
        [kpi("Sprzedaż netto", a["net"], "zł", "Wartość sprzedanych towarów bez VAT", b["net"]),
         kpi("Zysk", a["profit"], "zł", "Sprzedaż minus koszt zakupu sprzedanego towaru", b["profit"]),
         kpi("Liczba transakcji", a["docs"], "", "Paragony, faktury i wydania", b["docs"]),
         kpi("Średni koszyk", a["basket"], "zł", "Ile przeciętnie zostawia klient przy jednej transakcji", b["basket"])],
        cols(("Miesiąc" if by_month else "Dzień", None), ("Transakcji", ""), ("Sprzedaż", "zł"), ("Wcześniej", "zł")), rows,
        "Spadek przy tej samej liczbie transakcji oznacza mniejsze koszyki. Spadek liczby transakcji oznacza mniej klientów.",
        chart("bar", labels, "zł", ("Teraz", [values[k] for k in labels]), ("Wcześniej", [earlier[k] for k in labels])),
        month_note(p))


def weekdays(docs, p):
    now, _ = _split(docs, 1, p)
    net, count, seen = [0.0] * 7, [0] * 7, [set() for _ in range(7)]
    for r in now:
        i = r[1].weekday()
        net[i] += float(r[4] or 0)
        count[i] += 1
        seen[i].add(r[1])
    avg = [net[i] / len(seen[i]) if seen[i] else 0 for i in range(7)]
    opened = [i for i in range(7) if seen[i]]
    if not opened:
        return page("W tym okresie nie ma sprzedaży.", [], [], [], "Wybierz dłuższy okres.")
    best, worst = max(opened, key=lambda i: avg[i]), min(opened, key=lambda i: avg[i])
    return page(
        f"Najlepszy dzień to {WEEK[best]} (średnio {pl(avg[best])}), najsłabszy: {WEEK[worst]} ({pl(avg[worst])}).",
        [kpi("Najlepszy dzień, średnio", avg[best], "zł", WEEK[best]),
         kpi("Najsłabszy dzień, średnio", avg[worst], "zł", WEEK[worst])],
        cols(("Dzień tygodnia", None), ("Dni z obrotem", ""), ("Transakcji", ""), ("Średnio dziennie", "zł")),
        [[WEEK[i], len(seen[i]), count[i], round(avg[i], 2)] for i in opened],
        "Promocje ustawiaj na słabe dni, a w najlepsze pilnuj pełnej obsady i towaru na półkach.",
        chart("bar", WEEK, "zł", ("Średnia sprzedaż dzienna", avg)))


def sellers(docs, p):
    now, before = _split(docs, 1, p)
    groups = {}
    for i, part in enumerate((now, before)):
        for r in part:
            groups.setdefault(r[2] or "(nieznany)", ([], []))[i].append(r)
    data = [(name, _totals(a), _totals(b)) for name, (a, b) in groups.items() if a]
    data.sort(key=lambda x: -x[1]["net"])
    if not data:
        return page("W tym okresie nie ma sprzedaży.", [], [], [], "Wybierz dłuższy okres.")
    total = sum(a["net"] for _, a, _ in data)
    top = data[0]
    return page(
        f"{top[0]}: {pl(top[1]['net'])}, czyli {pl(top[1]['net'] * 100 / total, '%')} całej sprzedaży.",
        [kpi("Osób sprzedających", len(data), "", "Kto wystawił choć jeden dokument"),
         kpi("Sprzedaż razem", total, "zł", "Suma wszystkich sprzedawców", sum(b["net"] for _, _, b in data))],
        cols(("Sprzedawca", None), ("Sprzedaż", "zł"), ("Zysk", "zł"), ("Marża", "%"), ("Średni koszyk", "zł"),
             ("Zmiana sprzedaży", "%")),
        [[n, round(a["net"], 2), round(a["profit"], 2), round(a["margin"], 1), round(a["basket"], 2),
          change(a["net"], b["net"])] for n, a, b in data],
        "Porównuj średni koszyk, nie samą sprzedaż. Sama sprzedaż zależy też od liczby godzin na zmianie.",
        chart("hbar", [x[0] for x in data], "zł", ("Sprzedaż netto", [x[1]["net"] for x in data])))


def _products(raw):
    keys = ("symbol", "name", "group", "qty", "net", "cost", "loss")
    out = []
    for row in raw:
        r = dict(zip(keys, row))
        for k in keys[3:]:
            r[k] = float(r[k] or 0)
        r["profit"] = r["net"] - r["cost"]
        r["title"] = f"{r['symbol']} · {r['name']}"
        out.append(r)
    return out


def abc(products):
    items = sorted(_products(products), key=lambda r: -r["net"])
    total = sum(r["net"] for r in items if r["net"] > 0)
    if not total:
        return page("W tym okresie nie ma sprzedaży.", [], [], [], "Wybierz dłuższy okres.")
    running, rows, count, value = 0.0, [], {"A": 0, "B": 0, "C": 0}, {"A": 0.0, "B": 0.0, "C": 0.0}
    for r in items:
        if r["net"] <= 0:
            continue
        klass = "A" if running < total * 0.8 else "B" if running < total * 0.95 else "C"
        running += r["net"]
        count[klass] += 1
        value[klass] += r["net"]
        rows.append([klass, r["title"], r["qty"], round(r["net"], 2), round(r["profit"], 2),
                     round(r["profit"] * 100 / r["net"], 1)])
    return page(
        f"80% sprzedaży robi klasa A: {plural(count['A'], 'towar', 'towary', 'towarów')}. Pozostałe {count['B'] + count['C']} to tylko 20%.",
        [kpi("Klasa A", count["A"], "", f"Najważniejsze towary, {pl(value['A'])} sprzedaży"),
         kpi("Klasa B", count["B"], "", f"Średniaki, {pl(value['B'])}"),
         kpi("Klasa C", count["C"], "", f"Ogon asortymentu, {pl(value['C'])}")],
        cols(("Klasa", None), ("Towar", None), ("Sprzedano", "szt."), ("Sprzedaż", "zł"), ("Zysk", "zł"), ("Marża", "%")),
        rows, "Towarów z klasy A nie może zabraknąć. Z klasy C wybierz te, których nie warto więcej zamawiać.",
        chart("doughnut", ["Klasa A", "Klasa B", "Klasa C"], "zł", ("Sprzedaż", [value[k] for k in "ABC"])))


def margin(products):
    items = _products(products)
    net, profit = sum(r["net"] for r in items), sum(r["profit"] for r in items)
    bad = sorted((r for r in items if r["loss"] > 0), key=lambda r: -r["loss"])
    loss = sum(r["loss"] for r in bad)
    share = profit * 100 / net if net else 0
    return page(
        f"Z każdych 100 zł sprzedaży zostaje {pl(share)} zysku. Na sprzedaży poniżej kosztu przepadło {pl(loss)}.",
        [kpi("Marża", share, "%", "Jaka część sprzedaży to zysk"),
         kpi("Zysk", profit, "zł", "Sprzedaż minus koszt zakupu"),
         kpi("Strata poniżej kosztu", loss, "zł", "Tyle zabrakło do ceny zakupu"),
         kpi("Towarów ze stratą", len(bad), "", "Choć raz sprzedane poniżej kosztu")],
        cols(("Towar", None), ("Sprzedano", "szt."), ("Sprzedaż", "zł"), ("Zysk łącznie", "zł"), ("Strata", "zł")),
        [[r["title"], r["qty"], round(r["net"], 2), round(r["profit"], 2), round(r["loss"], 2)] for r in bad],
        "Sprawdź ceny sprzedaży z góry listy. Częsty powód to nowa, wyższa cena zakupu bez zmiany ceny na półce.",
        chart("hbar", [r["name"][:28] for r in bad[:8]], "zł", ("Strata", [r["loss"] for r in bad[:8]])))


def by_group(products):
    groups = {}
    for r in _products(products):
        g = groups.setdefault(r["group"], [0.0, 0.0, 0])
        g[0] += r["net"]
        g[1] += r["profit"]
        g[2] += 1
    data = sorted(groups.items(), key=lambda x: -x[1][1])
    if not data:
        return page("W tym okresie nie ma sprzedaży.", [], [], [], "Wybierz dłuższy okres.")
    total = sum(v[1] for _, v in data) or 1
    name, top = data[0]
    return page(
        f"Najwięcej zarabia grupa „{name}”: {pl(top[1])}, czyli {pl(top[1] * 100 / total, '%')} zysku.",
        [kpi("Grup ze sprzedażą", len(data), "", "Grupy towarów z kartoteki Subiekta")],
        cols(("Grupa", None), ("Towarów", ""), ("Sprzedaż", "zł"), ("Zysk", "zł"), ("Marża", "%")),
        [[n, v[2], round(v[0], 2), round(v[1], 2), round(v[1] * 100 / v[0], 1) if v[0] else 0] for n, v in data],
        "Kliknij grupę, żeby zobaczyć jej towary. Grupie z wysoką marżą i małą sprzedażą warto dać lepsze miejsce w sklepie.",
        chart("hbar", [n for n, _ in data[:10]], "zł", ("Zysk", [v[1] for _, v in data[:10]])))


def group_goods(products, group):
    """Towary jednej grupy sprzedane w okresie."""
    items = sorted((r for r in _products(products) if r["group"] == group), key=lambda r: -r["net"])
    if not items:
        return page("W tym okresie nic z tej grupy się nie sprzedało.", [], [], [], "Wybierz dłuższy okres.")
    net, profit = sum(r["net"] for r in items), sum(r["profit"] for r in items)
    return page(
        f"Sprzedaż grupy: {pl(net)}, zysk {pl(profit)}. Składa się na to {plural(len(items), 'towar', 'towary', 'towarów')}.",
        [kpi("Sprzedaż", net, "zł", "Netto w wybranym okresie"), kpi("Zysk", profit, "zł", "Sprzedaż minus koszt zakupu"),
         kpi("Marża", profit * 100 / net if net else 0, "%", "Ile zysku z każdych 100 zł")],
        cols(("Towar", None), ("Ilość", "szt."), ("Sprzedaż", "zł"), ("Zysk", "zł"), ("Marża", "%")),
        [[r["title"], round(r["qty"], 2), round(r["net"], 2), round(r["profit"], 2),
          round(r["profit"] * 100 / r["net"], 1) if r["net"] else 0] for r in items],
        "Kliknij nagłówek „Zysk” albo „Marża”, żeby zobaczyć, na czym w tej grupie zarabiasz.",
        chart("hbar", [r["title"][:40] for r in items[:10]], "zł", ("Sprzedaż", [r["net"] for r in items[:10]])))


def basket(pairs):
    rows = [[a, b, n, round(n * 100 / min(na, nb))] for a, b, n, na, nb in pairs]
    lead = (f"Najczęściej razem: „{rows[0][0]}” i „{rows[0][1]}” ({rows[0][2]} razy)." if rows
            else "W tym okresie żadna para towarów nie powtórzyła się co najmniej 3 razy.")
    return page(
        lead, [],
        cols(("Towar", None), ("Kupowany razem z", None), ("Ile razy", ""), ("Siła powiązania", "%")), rows,
        "Ustaw te towary obok siebie albo zrób z nich zestaw. Siła 60% znaczy: 6 na 10 kupujących rzadszy bierze też drugi.",
        chart("hbar", [f"{r[0][:16]} + {r[1][:16]}" for r in rows[:8]], "", ("Ile razy razem", [r[2] for r in rows[:8]])))


# ---------- asortyment: co rozwijać, co wycofać ----------

DECISIONS = {
    "Inwestuj": "dobrze schodzi i sprzedaje się lepiej niż rok temu",
    "Ma potencjał": "jeszcze niewiele sztuk, ale wysoka marża i sprzedaż rośnie",
    "Trzymaj": "stały, dobry towar",
    "Spada": "sprzedaje się o połowę gorzej niż rok temu",
    "Wycofaj": "leży na stanie i od pół roku nikt go nie kupił",
}
GOOD_SELLER, HIGH_MARGIN = 10, 45  # sztuk w 90 dni; marża w %


def assortment(data, today):
    """data: (sprzedaż z 90 dni, te same dni rok temu, stan magazynu)."""
    now_raw, before_raw, snapshot = data
    sellable = lambda rows: {r["symbol"]: r for r in _products(rows) if r["symbol"] != "—" and "KAUCJA" not in r["name"].upper()}
    now, before = sellable(now_raw), sellable(before_raw)
    items = {r["symbol"]: r for r in _items(snapshot) if "KAUCJA" not in str(r["nazwa"]).upper()}
    old = today - dt.timedelta(days=180)
    rows = []
    for symbol in {*now, *before, *items}:
        n, b, item = now.get(symbol), before.get(symbol), items.get(symbol)
        qty, was = n["qty"] if n else 0, b["qty"] if b else 0
        net, profit = (n["net"], n["profit"]) if n else (0, 0)
        margin_ = profit * 100 / net if net > 0 else 0
        stock_ = float(item["stan"]) if item else 0
        value = max(stock_, 0) * float((item or {}).get("cena") or 0)
        if item and stock_ > 0 and not any(d and d >= old for d in (item["ostatnia_sprzedaz"], item["ostatni_zakup"])) and not qty:
            decision = "Wycofaj"
        elif qty >= GOOD_SELLER and qty >= was * 1.2 and margin_ > 0:
            decision = "Inwestuj"
        elif was >= GOOD_SELLER and qty <= was * 0.5:
            decision = "Spada"
        elif qty >= GOOD_SELLER and margin_ > 0:
            decision = "Trzymaj"
        elif qty >= 3 and qty > was and margin_ >= HIGH_MARGIN:
            decision = "Ma potencjał"
        else:
            continue
        name = (n or b)["title"] if (n or b) else f"{symbol} · {item['nazwa']}"
        rows.append([decision, name, qty, was, round(profit, 2), round(margin_, 1), stock_, round(value, 2)])
    order = list(DECISIONS)
    # w każdej grupie najpierw to, co ma największe znaczenie w złotówkach
    rows.sort(key=lambda x: (order.index(x[0]), -(x[7] if x[0] == "Wycofaj" else x[4]), -x[3]))
    count = {d: sum(1 for x in rows if x[0] == d) for d in order}
    frozen = sum(x[7] for x in rows if x[0] == "Wycofaj")
    best = [x for x in rows if x[0] == "Inwestuj"][:8]
    return page(
        f"Warto inwestować w {plural(count['Inwestuj'], 'towar', 'towary', 'towarów')}. Do wycofania: {count['Wycofaj']}, "
        f"leży w nich {pl(frozen)}.",
        [kpi(d, count[d], "", DECISIONS[d]) for d in order],
        cols(("Decyzja", None), ("Towar", None), ("Sprzedane 90 dni", "szt."), ("Rok temu", "szt."), ("Zysk 90 dni", "zł"),
             ("Marża", "%"), ("Na stanie", "szt."), ("Wartość stanu", "zł")), rows,
        "Wpisz w wyszukiwarkę „Inwestuj” albo „Wycofaj”. Inwestuj: miej zapas i dobre miejsce na półce. "
        "Wycofaj: przecena i koniec zamówień.",
        chart("hbar", [x[1].split(" · ", 1)[-1][:28] for x in best], "zł", ("Zysk z 90 dni (Inwestuj)", [x[4] for x in best])),
        how=f"Porównujemy ostatnie 90 dni z tymi samymi dniami rok temu, więc sezon świąteczny porównuje się ze świątecznym. "
            f"„Dobrze schodzi” to co najmniej {GOOD_SELLER} sztuk w 90 dni, wysoka marża to {HIGH_MARGIN}% lub więcej. "
            "Towary, które nie pasują do żadnej grupy, pomijamy.")


def bestsellers(raw, today, months=6):
    keys = [divmod(today.year * 12 + today.month - 1 - back, 12) for back in range(months, -1, -1)]
    keys = [(y, m + 1) for y, m in keys]
    goods = {}
    for symbol, name, year, month, qty, net in raw:
        if "KAUCJA" in str(name).upper() or (year, month) not in keys:
            continue
        g = goods.setdefault(f"{symbol} · {name}", {"qty": 0.0, "net": dict.fromkeys(keys, 0.0)})
        g["qty"] += float(qty or 0)
        g["net"][(year, month)] += float(net or 0)
    labels = [f"{MONTHS[m - 1]} {y}" + (" (trwa)" if (y, m) == keys[-1] else "") for y, m in keys]
    data = sorted(goods.items(), key=lambda x: -sum(x[1]["net"].values()))[:200]
    if not data:
        return page("W ostatnich miesiącach nie ma sprzedaży.", [], [], [], "Sprawdź typy dokumentów w Ustawieniach.")
    full = keys[-2]  # ostatni pełny miesiąc
    best = max(goods.items(), key=lambda x: x[1]["net"][full])
    top = sorted(goods.items(), key=lambda x: -x[1]["net"][full])[:10]
    return page(
        f"{MONTHS[full[1] - 1].capitalize()}: najlepiej sprzedał się „{best[0].split(' · ', 1)[-1]}” ({pl(best[1]['net'][full])}).",
        [],
        cols(("Towar", None), ("Sztuk razem", "szt."), *((label, "zł") for label in labels), ("Razem", "zł")),
        [[name, round(g["qty"], 2), *(round(g["net"][k], 2) for k in keys), round(sum(g["net"].values()), 2)]
         for name, g in data],
        "Kliknij nazwę miesiąca, żeby ułożyć listę według tego miesiąca.",
        chart("hbar", [n.split(" · ", 1)[-1][:28] for n, _ in top], "zł", (f"Sprzedaż, {MONTHS[full[1] - 1]}", [g["net"][full] for _, g in top])),
        how="Sprzedaż netto towarów w kolejnych miesiącach. Na liście 200 towarów o największej sprzedaży w całym okresie.")


def discounts(raw):
    goods, people, total_net, total = {}, {}, 0.0, 0.0
    for seller, name, net, disc in raw:
        net, disc = float(net or 0), float(disc or 0)
        total_net += net
        total += disc
        if disc:
            g = goods.setdefault(name, [0.0, 0.0])
            g[0] += net
            g[1] += disc
            people[seller or "(nieznany)"] = people.get(seller or "(nieznany)", 0) + disc
    share = total * 100 / (total_net + total) if total_net + total else 0
    rows = [[n, round(v[0], 2), round(v[1], 2), round(v[1] * 100 / (v[0] + v[1]), 1) if v[0] + v[1] else 0]
            for n, v in sorted(goods.items(), key=lambda x: -x[1][1])]
    top = sorted(people.items(), key=lambda x: -x[1])[:8]
    return page(
        f"Na rabaty poszło {pl(total)}, czyli {pl(share, '%')} wartości przed rabatem.",
        [kpi("Udzielone rabaty", total, "zł", "Różnica między ceną przed i po rabacie"),
         kpi("Towarów z rabatem", len(rows), "", "Choć raz sprzedane taniej")],
        cols(("Towar", None), ("Sprzedaż po rabacie", "zł"), ("Rabat", "zł"), ("Średni rabat", "%")), rows,
        "Sprawdź największe pozycje: czy rabat był uzgodniony i czy marża go wytrzymuje.",
        chart("hbar", [n for n, _ in top], "zł", ("Rabat wg sprzedawcy", [v for _, v in top])))


def returns(raw):
    rows = [[n, d.strftime("%Y-%m-%d"), "Korekta faktury" if t == 6 else "Zwrot z paragonu", who or "(nieznany)",
             client or "—", round(abs(float(v or 0)), 2)] for n, d, t, who, client, v in raw]
    rows.sort(key=lambda x: x[1], reverse=True)
    total = sum(x[5] for x in rows)
    return page(
        f"Zwroty i korekty w okresie: {len(rows)} na {pl(total)}.",
        [kpi("Dokumentów", len(rows), "", "Korekty sprzedaży i zwroty"), kpi("Wartość netto", total, "zł", "Suma bez znaku")],
        cols(("Dokument", None), ("Data", None), ("Rodzaj", None), ("Wystawił", None), ("Klient", None), ("Netto", "zł")), rows,
        "Częste korekty u jednej osoby albo jednego klienta warto wyjaśnić.")


def unbilled(raw):
    rows = [[n, d.strftime("%Y-%m-%d"), who or "(nieznany)", client or "—", round(float(v or 0), 2)]
            for n, d, who, client, v in raw]
    rows.sort(key=lambda x: -x[4])
    total = sum(x[4] for x in rows)
    return page(
        f"Wydań WZ bez faktury i paragonu: {len(rows)}, na {pl(total)}.",
        [kpi("Wydań bez dokumentu sprzedaży", len(rows), "", "Towar wyszedł, sprzedaży nie udokumentowano"),
         kpi("Wartość netto", total, "zł", "Tyle towaru dotyczą")],
        cols(("Dokument", None), ("Data", None), ("Wystawił", None), ("Odbiorca", None), ("Netto", "zł")), rows,
        "Przed zamknięciem miesiąca wystaw brakujące faktury albo wyjaśnij, dlaczego ich nie będzie.")


def suppliers(raw, p):
    now, before = _split(raw, 1, p)
    groups = {}
    for i, part in enumerate((now, before)):
        for name, _, net in part:
            g = groups.setdefault(name or "(bez nazwy)", [0.0, 0.0, 0])
            g[i] += float(net or 0)
            g[2] += i == 0
    data = sorted(((n, v) for n, v in groups.items() if v[0]), key=lambda x: -x[1][0])
    total = sum(v[0] for _, v in data)
    if not data:
        return page("W tym okresie nie ma zakupów.", [], [], [], "Wybierz dłuższy okres.")
    return page(
        f"Zakupy: {pl(total)} u {len(data)} dostawców. Najwięcej: {data[0][0]} ({pl(data[0][1][0] * 100 / total, '%')}).",
        [kpi("Zakupy netto", total, "zł", "Faktury i przyjęcia zakupu", sum(v[1] for v in groups.values()), "down"),
         kpi("Dostawców", len(data), "", "U których były zakupy")],
        cols(("Dostawca", None), ("Dostaw", ""), ("Zakupy", "zł"), ("Wcześniej", "zł"), ("Zmiana", "%")),
        [[n, v[2], round(v[0], 2), round(v[1], 2), change(v[0], v[1])] for n, v in data],
        "Z największymi dostawcami negocjuj ceny i terminy. Przy jednym dominującym poszukaj zapasowego.",
        chart("hbar", [n[:28] for n, _ in data[:10]], "zł", ("Zakupy", [v[0] for _, v in data[:10]])))


LOW_MARGIN = 10  # %


def _active(data):
    """Towary na stanie lub sprzedawane, z ceną sprzedaży i kodem z kartoteki."""
    snapshot, cards = data
    by_symbol = {symbol: (float(price or 0), str(code or "").strip()) for symbol, price, code, _ in cards}
    return [(r, *by_symbol.get(r["symbol"], (0.0, ""))) for r in _items(snapshot) if "KAUCJA" not in str(r["nazwa"]).upper()]


def prices(data):
    rows = []
    for r, price, _ in _active(data):
        cost = float(r["cena"] or 0)
        if not price or not cost:
            continue
        margin_ = (price - cost) * 100 / price
        if margin_ < LOW_MARGIN:
            rows.append([f"{r['symbol']} · {r['nazwa']}", r["grupa"], round(cost, 2), round(price, 2), round(margin_, 1),
                         float(r["stan"]), float(r["sprzedane"])])
    rows.sort(key=lambda x: (-x[6], x[4]))
    below = sum(1 for x in rows if x[3] < x[2])
    return page(
        f"Cenę do sprawdzenia ma {plural(len(rows), 'towar', 'towary', 'towarów')}. Poniżej ceny zakupu: {below}.",
        [kpi("Marża poniżej 10%", len(rows), "", "Cena sprzedaży za blisko ceny zakupu"),
         kpi("Poniżej ceny zakupu", below, "", "Każda sprzedaż to strata")],
        cols(("Towar", None), ("Grupa", None), ("Ostatni zakup", "zł"), ("Cena sprzedaży", "zł"), ("Marża", "%"),
             ("Na stanie", "szt."), ("Sprzedane 90 dni", "szt.")), rows,
        "Zacznij od góry: to towary, które się sprzedają. Popraw cenę w kartotece Subiekta.",
        how="Porównujemy pierwszą cenę sprzedaży netto z kartoteki z ceną netto ostatniego zakupu. "
            "Bardzo duże różnice mogą oznaczać inną jednostkę na fakturze (karton zamiast sztuki).")


def audit(data):
    rows, counts = [], {}
    for r, price, code in _active(data):
        problems = [text for bad, text in (
            (float(r["stan"]) < 0, "ujemny stan"), (not price, "brak ceny sprzedaży"), (not code, "brak kodu kreskowego"),
            (float(r["stan"]) > 0 and not r["cena"], "brak ceny zakupu"), (r["grupa"] == "(bez grupy)", "brak grupy")) if bad]
        for text in problems:
            counts[text] = counts.get(text, 0) + 1
        if problems:
            rows.append([f"{r['symbol']} · {r['nazwa']}", ", ".join(problems), float(r["stan"]), float(r["sprzedane"])])
    rows.sort(key=lambda x: -x[3])
    return page(
        f"W kartotece {plural(len(rows), 'towar wymaga', 'towary wymagają', 'towarów wymaga')} uzupełnienia.",
        [kpi(k[0].upper() + k[1:], v, "", "Towary na stanie lub sprzedawane") for k, v in sorted(counts.items(), key=lambda x: -x[1])],
        cols(("Towar", None), ("Czego brakuje", None), ("Na stanie", "szt."), ("Sprzedane 90 dni", "szt.")), rows,
        "Uzupełniaj od góry. Kody kreskowe przyspieszają kasę, a ceny zakupu dają prawdziwy zysk w raportach.")


# ---------- towary i magazyn ----------

def _items(snapshot):
    return [dict(zip(stock.FIELDS, row)) for row in snapshot]


def reorder(snapshot, today, days=90, cover=30):
    rows = stock.order(_items(snapshot), today, days, cover)
    empty = sum(1 for r in rows if r[2] <= 0)
    value = sum(r[6] for r in rows)
    return page(
        f"Do domówienia: {plural(len(rows), 'towar', 'towary', 'towarów')}, ok. {pl(value)}. Braki na półce: {empty}.",
        [kpi("Do zamówienia", len(rows), "", f"Nie starczy na {cover} dni"),
         kpi("Już brak na stanie", empty, "", "Sprzedawały się, a półka jest pusta"),
         kpi("Koszt zamówienia", value, "zł", "Wg ostatniej ceny zakupu")],
        cols(("Towar", None), ("Dostawca", None), ("Na stanie", "szt."), (f"Sprzedane ({days} dni)", "szt."),
             ("Starczy na dni", ""), ("Zamówić", "szt."), ("Koszt", "zł")), rows,
        "Posortuj po dostawcy i wyślij jedno zamówienie do każdego. Uwzględnij zamówienia już złożone i sezon.",
        how=f"Bierzemy towary sprzedane co najmniej {stock.MIN_SOLD} razy (sztuki) w ostatnich {days} dniach. "
            f"Jeśli przy takim tempie stan nie starczy na {cover} dni, towar trafia na listę. Koszt to brakujące sztuki "
            "razy ostatnia cena zakupu. Pomijamy kaucje i towar sprzedany raz czy dwa.")


AGES = [(90, "3–6 miesięcy"), (180, "6–12 miesięcy"), (365, "1–2 lata"), (730, "ponad 2 lata")]


def dead(snapshot, today):
    rows = stock.idle(_items(snapshot), today, 90, 30)
    buckets = [0.0] * len(AGES)
    for r in rows:
        last = max((d for d in (r[3], r[4]) if d), default=None)
        age = (today - dt.datetime.strptime(last, "%Y-%m-%d")).days if last else 9999
        index = max(i for i, (days, _) in enumerate(AGES) if age >= days or i == 0)
        buckets[index] += r[2]
        r.insert(0, AGES[index][1])
    total = sum(buckets)
    stock_value = sum(g[3] for g in stock.groups(_items(snapshot), today, 90, 30))
    share = total * 100 / stock_value if stock_value else 0
    return page(
        f"W towarze, który od 3 miesięcy się nie rusza, leży {pl(total)}. To {pl(share, '%')} całego magazynu.",
        [kpi("Zamrożone pieniądze", total, "zł", "Towar bez sprzedaży i zakupu od 90 dni"),
         kpi("Pozycji", len(rows), "", "Różnych towarów"),
         kpi("W tym ponad rok", buckets[2] + buckets[3], "zł", "Najmniejsza szansa na sprzedaż po obecnej cenie")],
        cols(("Bez ruchu", None), ("Towar", None), ("Na stanie", "szt."), ("Wartość", "zł"), ("Ostatnia sprzedaż", None),
             ("Ostatni zakup", None), ("Dostawca", None)), rows,
        "Zacznij od góry listy: przecena, zestaw z towarem, który schodzi, albo zwrot do dostawcy.",
        chart("bar", [label for _, label in AGES], "zł", ("Wartość towaru", buckets)),
        how=f"Towary, które są na stanie, a od {today - dt.timedelta(days=90):%d.%m.%Y} nie było ani ich sprzedaży, ani zakupu. "
            "Wartość to stan razy ostatnia cena zakupu (bez VAT). To nie jest strata, tylko pieniądze leżące na półce.")


def rotation(snapshot, days=90, group=None):
    groups = {}
    for r in _items(snapshot):
        if group and r["grupa"] != group:
            continue
        g = groups.setdefault(f"{r['symbol']} · {r['nazwa']}" if group else r["grupa"], [0.0, 0.0])
        price = float(r["cena"] or 0)
        g[0] += max(float(r["stan"]), 0) * price
        g[1] += max(float(r["sprzedane"]), 0) * price
    value, sold = sum(g[0] for g in groups.values()), sum(g[1] for g in groups.values())
    cover = lambda v, s: round(v * days / s) if s else None
    data = sorted((x for x in groups.items() if any(x[1]) or not group), key=lambda x: -x[1][0])
    total_days = cover(value, sold)
    return page(
        (f"Przy obecnym tempie zapas wart {pl(value)} wystarczyłby na {total_days} dni sprzedaży." if total_days
         else "Brak sprzedaży w ostatnich 90 dniach, nie da się policzyć rotacji."),
        [kpi("Wartość magazynu", value, "zł", "Stan razy ostatnia cena zakupu"),
         kpi("Dni zapasu", total_days or 0, "dni", "Im mniej, tym szybciej pieniądze wracają"),
         kpi("Obrotów w roku", sold * 365 / days / value if value else 0, "", "Ile razy w roku magazyn się wymienia")],
        cols(("Towar" if group else "Grupa", None), ("Wartość zapasu", "zł"), ("Sprzedane w 90 dni (koszt)", "zł"), ("Dni zapasu", "")),
        [[n, round(v, 2), round(s, 2), cover(v, s)] for n, (v, s) in data],
        ("Towar z setkami dni zapasu zamawiaj rzadziej i w mniejszych ilościach. Kreska znaczy: brak sprzedaży w 90 dni." if group
         else "Kliknij grupę, żeby zobaczyć jej towary. Grupy z setkami dni zapasu zamawiaj rzadziej i w mniejszych ilościach."),
        chart("hbar", [n for n, _ in data[:10]], "zł", ("Wartość zapasu", [v for _, (v, _) in data[:10]])))


def price_changes(raw):
    rows = []
    for symbol, name, supplier, old, new, qty, date in raw:
        old, new, qty = float(old), float(new), float(qty)
        pct = (new - old) * 100 / old
        if abs(pct) >= 1:
            rows.append([f"{symbol} · {name}", supplier, round(old, 2), round(new, 2), round(pct, 1),
                         round((new - old) * qty, 2), date.strftime("%Y-%m-%d")])
    rows.sort(key=lambda r: -r[5])
    up = [r for r in rows if r[4] > 0]
    extra = sum(r[5] for r in up)
    return page(
        f"Dostawcy podnieśli cenę na {len(up)} towarach. Na ostatnich dostawach kosztowało to {pl(extra)} więcej.",
        [kpi("Podwyżki", len(up), "", "Towary droższe niż przy poprzednim zakupie"),
         kpi("Obniżki", len(rows) - len(up), "", "Towary tańsze niż poprzednio"),
         kpi("Dodatkowy koszt", extra, "zł", "Różnica ceny razy kupiona ilość")],
        cols(("Towar", None), ("Dostawca", None), ("Poprzednio", "zł"), ("Teraz", "zł"), ("Zmiana", "%"),
             ("Wpływ na koszt", "zł"), ("Data zakupu", None)), rows,
        "Przy podwyżkach sprawdź, czy cena sprzedaży też poszła w górę. Duże skoki porównaj z innym dostawcą.",
        note="Zakupy z ostatnich 90 dni. Bardzo duże skoki mogą oznaczać inną jednostkę na fakturze (karton zamiast sztuki).")


# ---------- klienci ----------

CUSTOMER_NOTE = "Tylko sprzedaż z nabywcą (głównie faktury). Paragony bez nabywcy nie wiadomo czyje są."
SEGMENT_HELP = {
    "Stali": "kupują często i niedawno", "Aktywni": "kupili w ostatnich 3 miesiącach",
    "Stygnący": "cisza od 3 do 6 miesięcy", "Utraceni": "cisza ponad pół roku, wcześniej wracali",
    "Jednorazowi": "kupili raz lub dwa i nie wrócili",
}


def _customers(raw, today):
    keys = ("name", "first", "last", "docs", "docs_year", "year", "previous")
    out = []
    for row in raw:
        r = dict(zip(keys, row))
        r["year"], r["previous"] = float(r["year"] or 0), float(r["previous"] or 0)
        r["idle"] = max((today - r["last"]).days, 0)
        r["segment"] = ("Stali" if r["idle"] <= 60 and r["docs_year"] >= 6 else "Aktywni" if r["idle"] <= 90
                        else "Jednorazowi" if r["docs"] < 3 else "Stygnący" if r["idle"] <= 180 else "Utraceni")
        out.append(r)
    return out


def customers(raw, today):
    items = sorted(_customers(raw, today), key=lambda r: -r["year"])
    total = sum(r["year"] for r in items)
    top = sum(r["year"] for r in items[:5])
    active = [r for r in items if r["year"] > 0]
    share = top * 100 / total if total else 0
    return page(
        f"5 największych klientów daje {pl(share, '%')} sprzedaży z nabywcą ({pl(top)} z {pl(total)} w 12 miesięcy).",
        [kpi("Klientów kupujących", len(active), "", "W ostatnich 12 miesiącach"),
         kpi("Sprzedaż tym klientom", total, "zł", "Ostatnie 12 miesięcy", sum(r["previous"] for r in items))],
        cols(("Klient", None), ("Segment", None), ("Ostatnie 12 mies.", "zł"), ("Rok wcześniej", "zł"),
             ("Zakupów w roku", ""), ("Dni od ostatniego", "")),
        [[r["name"], r["segment"], round(r["year"], 2), round(r["previous"], 2), r["docs_year"], r["idle"]]
         for r in items if r["year"] or r["previous"]],
        "Im większy udział kilku klientów, tym większe ryzyko. O największych dbaj osobiście.",
        chart("hbar", [r["name"][:28] for r in items[:8]], "zł", ("Sprzedaż 12 mies.", [r["year"] for r in items[:8]])),
        CUSTOMER_NOTE)


def lost(raw, today):
    items = [r for r in _customers(raw, today) if r["segment"] in ("Stygnący", "Utraceni")]
    items.sort(key=lambda r: -(r["year"] + r["previous"]))
    value = sum(r["year"] + r["previous"] for r in items)
    return page(
        f"{len(items)} stałych kiedyś klientów nie kupiło nic od ponad 3 miesięcy. W ostatnich 2 latach zostawili {pl(value)}.",
        [kpi("Do odzyskania", len(items), "", "Co najmniej 3 zakupy w historii, teraz cisza"),
         kpi("Ich zakupy w 2 lata", value, "zł", "Tyle jest do stracenia na stałe")],
        cols(("Klient", None), ("Segment", None), ("Ostatni zakup", None), ("Dni ciszy", ""), ("Zakupów łącznie", ""),
             ("Ostatnie 2 lata", "zł")),
        [[r["name"], r["segment"], r["last"].strftime("%Y-%m-%d"), r["idle"], r["docs"],
          round(r["year"] + r["previous"], 2)] for r in items],
        "Zadzwoń do pięciu z góry listy w tym tygodniu. Zapytaj, czego brakowało.", note=CUSTOMER_NOTE)


def segments(raw, today):
    items = _customers(raw, today)
    names = list(SEGMENT_HELP)
    count = [sum(1 for r in items if r["segment"] == n) for n in names]
    value = [sum(r["year"] for r in items if r["segment"] == n) for n in names]
    return page(
        f"Stałych klientów: {count[0]}. Stygnących i utraconych: {count[2] + count[3]}.",
        [kpi(n, count[i], "", SEGMENT_HELP[n]) for i, n in enumerate(names)],
        cols(("Segment", None), ("Co oznacza", None), ("Klientów", ""), ("Sprzedaż 12 mies.", "zł")),
        [[n, SEGMENT_HELP[n], count[i], round(value[i], 2)] for i, n in enumerate(names)],
        "Stałych nagradzaj, stygnącym przypomnij się teraz, zanim przejdą do utraconych.",
        chart("doughnut", names, "", ("Klientów", count)), CUSTOMER_NOTE)


# ---------- finanse ----------

def _open(raw, typ):
    return [r for r in (dict(zip(settle.FIELDS, row)) for row in raw) if r["typ"] == typ]


def _aging(raw, today, typ, who, verb, todo):
    """Świeże pozycje osobno od starszych niż rok, bo te drugie to zwykle sprawy do wyjaśnienia, nie do ściągnięcia."""
    items = _open(raw, typ)
    total, fresh, late, by_who, rows = 0.0, 0.0, 0.0, {}, []
    for r in items:
        amount, due = float(r["kwota"]), r["termin"] or r["data"]
        days = max((today - due).days, 0)
        name = r["kontrahent"] or "(brak nazwy)"
        total += amount
        if days <= 365:
            fresh += amount
            late += amount if days else 0
        by_who[name] = by_who.get(name, 0) + amount
        rows.append([r["dokument"], name, r["data"].strftime("%Y-%m-%d"), due.strftime("%Y-%m-%d"), days, round(amount, 2)])
    rows.sort(key=lambda x: -x[5])
    top = sorted(by_who.items(), key=lambda x: -x[1])[:8]
    unpaid = sum(1 for r in items if not r["czesciowo"])
    note = ""
    if items and unpaid / len(items) > 0.5:
        note = (f"Przy {round(unpaid * 100 / len(items))}% pozycji w Subiekcie nie ma przypisanej żadnej wpłaty. "
                "Jeśli pieniądze przeszły, ale nikt ich nie rozliczył z dokumentem, kwoty są zawyżone.")
    how = ""
    if items:
        how = (f"To lista nierozliczonych dokumentów z modułu rozrachunków Subiekta ({len(items)} szt., od "
               f"{min(r['data'] for r in items).year} r.). Każdy numer z listy niżej można tam wyszukać. "
               f"Największy jeden kontrahent to {pl(top[0][1] * 100 / total, '%')} całej sumy.")
    return page(
        f"{verb} {pl(fresh)} z ostatniego roku. Starszych, nierozliczonych pozycji jest jeszcze na {pl(total - fresh)}.",
        [kpi("Z ostatniego roku", fresh, "zł", "W terminie albo po terminie nie dłużej niż rok"),
         kpi("W tym po terminie", late, "zł", "Tym warto się zająć najpierw"),
         kpi("Starsze niż rok", total - fresh, "zł", "Do wyjaśnienia: zapłacone, ale nierozliczone, albo nie do odzyskania"),
         kpi("Razem w Subiekcie", total, "zł", "Suma wszystkich nierozliczonych")],
        cols(("Dokument", None), (who, None), ("Data", None), ("Termin", None), ("Dni po terminie", ""), ("Kwota", "zł")),
        rows, todo,
        chart("hbar", [n[:28] for n, _ in top], "zł", ("Nierozliczone", [v for _, v in top])), note, how)


def receivables(raw, today):
    return _aging(raw, today, 39, "Klient", "Klienci są winni",
                  "Zacznij od świeżych pozycji po terminie. Stare przejrzyj z księgową i rozlicz albo spisz.")


def payables(raw, today):
    return _aging(raw, today, 40, "Dostawca", "Dostawcom jesteśmy winni",
                  "Zapłać najpierw świeże zaległości. Stare pozycje sprawdź z wyciągami i rozlicz w Subiekcie.")


def cashflow(raw, today, horizon=30):
    weeks = math.ceil(horizon / 7)
    inflow, outflow, rows = [0.0] * weeks, [0.0] * weeks, []
    for r in (dict(zip(settle.FIELDS, row)) for row in raw):
        due = r["termin"] or r["data"]
        ahead = (due - today).days
        if not 0 <= ahead < horizon:
            continue
        amount = float(r["kwota"])
        (inflow if r["typ"] == 39 else outflow)[ahead // 7] += amount
        rows.append([due.strftime("%Y-%m-%d"), "wpływ" if r["typ"] == 39 else "wydatek", r["kontrahent"],
                     r["dokument"], round(amount if r["typ"] == 39 else -amount, 2)])
    rows.sort()
    plus, minus = sum(inflow), sum(outflow)
    labels = [f"{(today + dt.timedelta(days=7 * i)):%d.%m}–{(today + dt.timedelta(days=min(7 * i + 6, horizon - 1))):%d.%m}"
              for i in range(weeks)]
    return page(
        f"W najbliższe {horizon} dni przypada do zapłaty {pl(minus)}, a od klientów powinno wpłynąć {pl(plus)}.",
        [kpi("Powinno wpłynąć", plus, "zł", "Faktury sprzedaży z terminem w tym czasie"),
         kpi("Trzeba zapłacić", minus, "zł", "Faktury zakupu z terminem w tym czasie"),
         kpi("Różnica", plus - minus, "zł", "Na minusie oznacza, że trzeba mieć zapas gotówki")],
        cols(("Termin", None), ("Rodzaj", None), ("Kontrahent", None), ("Dokument", None), ("Kwota", "zł")), rows,
        "Sprawdzaj w poniedziałek. Jeśli wydatki wyprzedzają wpływy, wcześniej przypomnij klientom o płatnościach.",
        chart("bar", labels, "zł", ("Wpływy", inflow), ("Wydatki", outflow)),
        "Tylko terminy z dokumentów. Bez zaległości, bieżącej sprzedaży gotówkowej, pensji i podatków.")


# ---------- katalog ----------

# klucz: (sekcja, nazwa, pytanie, ikona, potrzebne dane, czy zależy od wybranego okresu)
# ---------- raporty znane z konkurencji i analizy opłacalności ----------

def yearly_goods_sql(today, types):
    return products_sql(today - dt.timedelta(days=365), today + dt.timedelta(days=1), types)


def newcomers_sql(since, sales, buying):
    """Towary kupione pierwszy raz od daty `since` i nigdy wcześniej niesprzedawane."""
    qty = f"p.ob_IloscMag * {_SIGN}"
    return f"""WITH z AS (
                   SELECT p.ob_TowId AS tow, MIN(d.dok_DataWyst) AS od, SUM({qty}) AS ile FROM {_JOIN}
                   WHERE d.dok_Typ IN ({_marks(buying)}) AND d.dok_Status <> 0 GROUP BY p.ob_TowId HAVING MIN(d.dok_DataWyst) >= ?),
               s AS (
                   SELECT p.ob_TowId AS tow, MIN(d.dok_DataWyst) AS od, SUM({qty}) AS ile, SUM(p.ob_WartNetto * {_SIGN}) AS netto,
                          SUM(ISNULL(p.ob_WartMag, 0) * {_SIGN}) AS koszt FROM {_JOIN}
                   WHERE d.dok_Typ IN ({_marks(sales)}) AND d.dok_Status <> 0 GROUP BY p.ob_TowId)
               SELECT t.tw_Symbol, t.tw_Nazwa, z.od, z.ile, ISNULL(s.ile, 0), ISNULL(s.netto, 0), ISNULL(s.koszt, 0)
               FROM z JOIN tw__Towar t ON t.tw_Id = z.tow LEFT JOIN s ON s.tow = z.tow
               WHERE t.tw_Rodzaj = 1 AND z.ile > 0 AND (s.od IS NULL OR s.od >= z.od)""", [*buying, since, *sales]


def seasons_sql(today, types):
    """Sprzedaż grup w 24 pełnych miesiącach."""
    end = today.replace(day=1)
    return f"""SELECT ISNULL(g.grt_Nazwa, '(bez grupy)'), YEAR(d.dok_DataWyst), MONTH(d.dok_DataWyst), SUM(p.ob_WartNetto * {_SIGN})
               FROM {_JOIN} LEFT JOIN tw__Towar t ON t.tw_Id = p.ob_TowId LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
               GROUP BY g.grt_Nazwa, YEAR(d.dok_DataWyst), MONTH(d.dok_DataWyst)""", [*types, end.replace(year=end.year - 2), end]


def group_seasons_sql(today, types, group):
    """To samo dla towarów jednej grupy (nazwa grupy tak jak w Subiekcie)."""
    end = today.replace(day=1)
    return f"""SELECT ISNULL(t.tw_Symbol, '—') + ' · ' + ISNULL(t.tw_Nazwa, '(usługi i pozycje jednorazowe)'),
                      YEAR(d.dok_DataWyst), MONTH(d.dok_DataWyst), SUM(p.ob_WartNetto * {_SIGN})
               FROM {_JOIN} LEFT JOIN tw__Towar t ON t.tw_Id = p.ob_TowId LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa
               WHERE d.dok_Typ IN ({_marks(types)}) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ?
                 AND ISNULL(g.grt_Nazwa, '(bez grupy)') = ?
               GROUP BY t.tw_Symbol, t.tw_Nazwa, YEAR(d.dok_DataWyst), MONTH(d.dok_DataWyst)""", [
        *types, end.replace(year=end.year - 2), end, group]


def hours_sql(start, end, types):
    """Paragony z godziną wydruku na drukarce fiskalnej (dokumenty bez godziny wracają jako NULL)."""
    docs, params = docs_sql(start, end, types)
    return f"""WITH dok AS ({docs})
               SELECT DATEPART(hour, d.dok_FiskalizacjaData), COUNT(*), SUM(k.netto), COUNT(DISTINCT CAST(k.data AS date))
               FROM dok k JOIN dok__Dokument d ON d.dok_Id = k.id GROUP BY DATEPART(hour, d.dok_FiskalizacjaData)""", params


def documents_sql(start, end, types):
    docs, params = docs_sql(start, end, types)
    return f"""WITH dok AS ({docs})
               SELECT d.dok_Typ, COUNT(*), SUM(k.netto), SUM(k.koszt), SUM(d.dok_WartBrutto),
                      SUM(ISNULL(d.dok_KwGotowka, 0)), SUM(ISNULL(d.dok_KwKarta, 0))
               FROM dok k JOIN dok__Dokument d ON d.dok_Id = k.id GROUP BY d.dok_Typ""", params


def punctuality_sql(since):
    """Należności z odroczonym terminem: zapłacone (z datą ostatniej wpłaty) i otwarte."""
    return """SELECT (SELECT TOP 1 adr_Nazwa FROM adr__Ewid WHERE adr_IdObiektu = f.nzf_IdObiektu AND adr_TypAdresu = 1),
                     f.nzf_TerminPlatnosci, CASE WHEN f.nzf_Wartosc = 0 THEN f.nzf_DataOstatniejSplaty END, f.nzf_Wartosc
              FROM nz__Finanse f
              WHERE f.nzf_Typ = 39 AND f.nzf_TerminPlatnosci > f.nzf_Data AND f.nzf_Data >= ?""", [since]


def places_sql(today, types):
    docs, params = docs_sql(today - dt.timedelta(days=365), today + dt.timedelta(days=1), types)
    return f"""WITH dok AS ({docs})
               SELECT ISNULL(NULLIF(LTRIM(RTRIM(a.adr_Miejscowosc)), ''), '(brak miejscowości)'), COUNT(DISTINCT k.klient), COUNT(*),
                      SUM(k.netto), SUM(k.netto - k.koszt)
               FROM dok k JOIN adr__Ewid a ON a.adr_IdObiektu = k.klient AND a.adr_TypAdresu = 1
               GROUP BY ISNULL(NULLIF(LTRIM(RTRIM(a.adr_Miejscowosc)), ''), '(brak miejscowości)')""", params


def losses_sql(since):
    """Rozchody (RW, 13) i przychody wewnętrzne (PW, 12): towar, który zniknął albo znalazł się bez zakupu i sprzedaży."""
    return """SELECT t.tw_Symbol + ' · ' + t.tw_Nazwa, d.dok_Typ, SUM(p.ob_IloscMag), SUM(ISNULL(p.ob_WartMag, 0)), MAX(d.dok_DataWyst)
              FROM dok__Dokument d JOIN dok_Pozycja p ON p.ob_DokMagId = d.dok_Id JOIN tw__Towar t ON t.tw_Id = p.ob_TowId
              WHERE d.dok_Typ IN (12, 13) AND d.dok_Status <> 0 AND d.dok_DataWyst >= ?
              GROUP BY t.tw_Symbol, t.tw_Nazwa, d.dok_Typ""", [since]


def cash_sql(today):
    """Dokumenty kasowe KP (17) i KW (18) z 12 miesięcy."""
    year, month = divmod(today.year * 12 + today.month - 12, 12)
    return """SELECT YEAR(nzf_Data), MONTH(nzf_Data), nzf_Typ, COUNT(*), SUM(nzf_Wartosc) FROM nz__Finanse f
              WHERE nzf_Typ IN (17, 18) AND nzf_Data >= ? AND nzf_Data < ?
              GROUP BY YEAR(nzf_Data), MONTH(nzf_Data), nzf_Typ""", [dt.datetime(year, month + 1, 1), today + dt.timedelta(days=1)]


def _goods(raw):
    return [r for r in _products(raw) if r["symbol"] != "—" and "KAUCJA" not in r["name"].upper()]


PRICE_CLASSES = {
    "Dobra cena, dobry ruch": "dobrze schodzi z marżą powyżej średniej sklepu",
    "Warto pokazać": "wysoka marża, ale mało kto kupuje",
    "Za tania": "dobrze schodzi, a zostaje na niej mało",
    "Słaby towar": "mało sztuk i niska marża",
}


def price_map(data):
    """data jak w assortment: liczy się sprzedaż z 90 dni."""
    goods = [r for r in _goods(data[0]) if r["net"] > 0 and r["qty"] > 0]
    net = sum(r["net"] for r in goods)
    average = sum(r["profit"] for r in goods) * 100 / net if net else 0
    names, rows = list(PRICE_CLASSES), []
    for r in goods:
        margin_ = r["profit"] * 100 / r["net"]
        good, sells = margin_ >= average, r["qty"] >= GOOD_SELLER
        kind = names[0 if good and sells else 1 if good else 2 if sells else 3]
        rows.append([kind, r["title"], r["group"], r["qty"], round(r["net"] / r["qty"], 2), round(margin_, 1),
                     round(r["net"], 2), round(r["profit"], 2)])
    rows.sort(key=lambda x: (names.index(x[0]), -x[6]))
    count = {n: sum(1 for x in rows if x[0] == n) for n in names}
    share = {n: sum(x[7] for x in rows if x[0] == n) for n in names}
    return page(
        f"Dobrą cenę i dobry ruch ma {plural(count[names[0]], 'towar', 'towary', 'towarów')}. "
        f"Za tanio sprzedajesz {plural(count[names[2]], 'towar', 'towary', 'towarów')}, które dobrze schodzą.",
        [kpi(n, count[n], "", PRICE_CLASSES[n]) for n in names],
        cols(("Ocena", None), ("Towar", None), ("Grupa", None), ("Sprzedane 90 dni", "szt."), ("Średnia cena netto", "zł"),
             ("Marża", "%"), ("Sprzedaż", "zł"), ("Zysk", "zł")), rows,
        "„Za tania”: podnieś cenę o kilka procent, zacznij od największej sprzedaży. „Warto pokazać”: daj lepsze miejsce na półce. "
        "„Słaby towar”: nie zamawiaj ponownie.",
        chart("hbar", names, "zł", ("Zysk z 90 dni", [share[n] for n in names])),
        how=f"Średnia marża sklepu z ostatnich 90 dni to {pl(average, '%')} i z nią porównujemy każdy towar. "
            f"„Dobrze schodzi” to co najmniej {GOOD_SELLER} sztuk w tym czasie.")


def stock_return(data):
    """data: (sprzedaż z 12 miesięcy, stan magazynu). Zysk roczny na złotówkę leżącą w towarze."""
    sold = {r["symbol"]: r for r in _goods(data[0])}
    rows, profit_all, value_all = [], 0.0, 0.0
    for item in _items(data[1]):
        value = float(item["stan"]) * float(item["cena"] or 0)
        if value < 20 or "KAUCJA" in str(item["nazwa"]).upper():  # jedna tania sztuka na półce daje przypadkowo ogromny wynik
            continue
        r = sold.get(item["symbol"])
        profit = r["profit"] if r else 0.0
        profit_all, value_all = profit_all + profit, value_all + value
        rows.append([f"{item['symbol']} · {item['nazwa']}", item["grupa"], round(value, 2), round(profit, 2),
                     round(profit * 100 / r["net"], 1) if r and r["net"] > 0 else None, round(profit / value, 2)])
    rows.sort(key=lambda x: -x[5])
    idle = [x for x in rows if x[5] < 0.2]
    groups = {}
    for x in rows:
        g = groups.setdefault(x[1], [0.0, 0.0])
        g[0], g[1] = g[0] + x[3], g[1] + x[2]
    top = sorted(groups.items(), key=lambda g: -g[1][0] / g[1][1])[:10]
    return page(
        f"Każda złotówka w towarze zarobiła w rok {pl(profit_all * 100 / value_all if value_all else 0, 'gr')}. "
        f"Najsłabiej pracuje {plural(len(idle), 'towar', 'towary', 'towarów')} za {pl(sum(x[2] for x in idle))}.",
        [kpi("Zysk z 12 miesięcy", profit_all, "zł", "Z towarów, które są teraz na stanie"),
         kpi("Pieniądze w towarze", value_all, "zł", "Stan razy ostatnia cena zakupu"),
         kpi("Leżą prawie bez zysku", sum(x[2] for x in idle), "zł", "Towary, które oddały mniej niż 20 gr z każdej złotówki")],
        cols(("Towar", None), ("Grupa", None), ("Wartość zapasu", "zł"), ("Zysk 12 mies.", "zł"), ("Marża", "%"), ("Zysk z 1 zł", "zł")), rows,
        "Góra listy: tu dokładaj pieniądze i pilnuj, żeby nie zabrakło. Dół listy: nie zamawiaj, dopóki zapas nie zejdzie.",
        chart("hbar", [n for n, _ in top], "zł", ("Zysk z 1 zł w towarze", [a / b for _, (a, b) in top])),
        how="Zysk z ostatnich 12 miesięcy dzielimy przez dzisiejszą wartość zapasu. Pomijamy towary, których na półce jest mniej niż za 20 zł.")


def newcomers(raw, today):
    rows = []
    for symbol, name, since, bought, sold, net, cost in raw:
        bought, sold, net, cost = (float(v or 0) for v in (bought, sold, net, cost))
        age, part = (today - since).days, sold * 100 / bought
        state = "Przyjął się" if part >= 50 else "Za wcześnie" if age < 30 else "Idzie powoli" if sold > 0 else "Stoi"
        rows.append([state, f"{symbol} · {name}", since.strftime("%Y-%m-%d"), bought, sold, round(part, 1), round(net - cost, 2)])
    order = ["Przyjął się", "Stoi", "Idzie powoli", "Za wcześnie"]
    rows.sort(key=lambda x: (order.index(x[0]), -x[6]))
    count = {s: sum(1 for x in rows if x[0] == s) for s in order}
    return page(
        f"W 120 dni doszło {plural(len(rows), 'nowy towar', 'nowe towary', 'nowych towarów')}. "
        f"Przyjęło się: {count['Przyjął się']}, nie sprzedała się ani sztuka: {count['Stoi']}.",
        [kpi(s, count[s], "", h) for s, h in zip(order, ("Sprzedana co najmniej połowa zakupu", "Ponad 30 dni bez sprzedaży",
                                                       "Sprzedaje się, ale mniej niż połowa", "Krócej niż 30 dni w sklepie"))],
        cols(("Ocena", None), ("Towar", None), ("Pierwszy zakup", None), ("Kupione", "szt."), ("Sprzedane", "szt."),
             ("Sprzedane z zakupu", "%"), ("Zysk", "zł")), rows,
        "Co się przyjęło, domów. Co stoi ponad miesiąc, przestaw w lepsze miejsce albo oddaj dostawcy.",
        how="Nowy towar to taki, który pierwszy raz pojawił się na dokumencie zakupu w ostatnich 120 dniach.")


def seasons(raw, today, what="Grupa"):
    end = today.year * 12 + today.month - 1
    slots, groups = list(range(end - 12, end)), {}
    now, before = [0.0] * 12, [0.0] * 12
    for name, year, month, net in raw:
        at, net = int(year) * 12 + int(month) - 1 - (end - 12), float(net or 0)
        if at >= 0:
            now[at] += net
            groups.setdefault(name, [0.0] * 12)[at] += net
        else:
            before[at + 12] += net
    label = lambda s: f"{MONTHS[s % 12][:3]} {s // 12 % 100:02d}"
    if not any(now):
        return page("Nie ma jeszcze pełnego miesiąca sprzedaży.", [], [], [], "Wróć tu po miesiącu.")
    best, worst = max(range(12), key=lambda i: now[i]), min(range(12), key=lambda i: now[i])
    rows = [[n, MONTHS[slots[max(range(12), key=lambda i: v[i])] % 12], round(sum(v), 2), *(round(x, 2) for x in v)]
            for n, v in sorted(groups.items(), key=lambda x: -sum(x[1]))]
    return page(
        f"Najmocniejszy był {MONTHS[slots[best] % 12]} ({pl(now[best])}), najsłabszy {MONTHS[slots[worst] % 12]} ({pl(now[worst])}).",
        [kpi("Najlepszy miesiąc", now[best], "zł", label(slots[best])), kpi("Najsłabszy miesiąc", now[worst], "zł", label(slots[worst])),
         kpi("Średnio miesięcznie", sum(now) / 12, "zł", "Z 12 pełnych miesięcy", sum(before) / 12 if any(before) else None)],
        cols((what, None), ("Najlepszy miesiąc", None), ("Razem", "zł"), *((label(s), "zł") for s in slots)), rows,
        ("Kliknij grupę, żeby zobaczyć jej towary. " if what == "Grupa" else "") + "Sprawdź najlepszy miesiąc i zamów towar z wyprzedzeniem. Po sezonie wyprzedaj resztki od razu.",
        chart("line", [label(s) for s in slots], "zł", ("Ostatnie 12 miesięcy", now), ("Rok wcześniej", before)),
        how="Sprzedaż netto z 12 pełnych miesięcy. Bieżącego miesiąca nie ma, bo jeszcze trwa.")


def hours(raw):
    timed = sorted((int(h), n, float(net or 0)) for h, n, net, _ in raw if h is not None)
    missing = sum(n for h, n, _, _ in raw if h is None)
    if not timed:
        return page("W tym okresie nie ma paragonów z godziną.", [], [], [], "Godzinę ma tylko paragon wydrukowany na drukarce fiskalnej.")
    days = max(d for h, _, _, d in raw if h is not None)
    best, quiet = max(timed, key=lambda x: x[1]), min(timed, key=lambda x: x[1])
    span = lambda h: f"{h}:00–{h + 1}:00"
    return page(
        f"Największy ruch jest w godzinach {span(best[0])}: {plural(best[1], 'paragon', 'paragony', 'paragonów')}.",
        [kpi("Najwięcej paragonów", best[1], "", span(best[0])), kpi("Najmniej paragonów", quiet[1], "", span(quiet[0]))],
        cols(("Godzina", None), ("Paragonów", ""), ("Sprzedaż netto", "zł"), ("Średni paragon", "zł")),
        [[f"{h:02d}:00", n, round(net, 2), round(net / n, 2)] for h, n, net in timed],
        "W najlepszych godzinach pilnuj obsady kasy. Dostawy i wykładanie towaru planuj na spokojne.",
        chart("bar", [f"{h}:00" for h, _, _ in timed], "", ("Paragonów", [n for _, n, _ in timed])),
        f"Bez godziny są {plural(missing, 'dokument', 'dokumenty', 'dokumentów')} (faktury, WZ i paragony bez wydruku). Nie ma ich w tym raporcie."
        if missing else "", how=f"Godzina pochodzi z drukarki fiskalnej. Dni z paragonami: {days}.")


DOC_NAMES = {2: "Faktury", 6: "Korekty faktur", 11: "Wydania WZ", 14: "Zwroty", 21: "Paragony"}


def documents(raw):
    rows = []
    for typ, n, net, cost, gross, cash, card in raw:
        net, cost, gross, cash, card = (float(v or 0) for v in (net, cost, gross, cash, card))
        # WZ nie ma zapłaty na dokumencie
        later = None if typ == 11 else round(gross - cash - card, 2)
        rows.append([DOC_NAMES.get(typ, f"Typ {typ}"), n, round(net, 2), round(net - cost, 2), round(cash, 2), round(card, 2), later])
    rows.sort(key=lambda x: -x[2])
    if not rows:
        return page("W tym okresie nie ma sprzedaży.", [], [], [], "Wybierz dłuższy okres.")
    total = sum(x[2] for x in rows)
    return page(
        f"Najwięcej sprzedaży idzie przez: {rows[0][0].lower()} ({pl(rows[0][2] * 100 / total if total else 0, '%')}).",
        [kpi("Gotówka", sum(x[4] for x in rows), "zł", "Zapłacone od razu, brutto"),
         kpi("Karta", sum(x[5] for x in rows), "zł", "Tylko gdy karta jest wpisana w Subiekcie"),
         kpi("Do zapłaty później", sum(x[6] or 0 for x in rows), "zł", "Przelewy i odroczone terminy, brutto")],
        cols(("Dokument", None), ("Liczba", ""), ("Sprzedaż netto", "zł"), ("Zysk", "zł"), ("Gotówka", "zł"), ("Karta", "zł"),
             ("Do zapłaty później", "zł")), rows,
        "Jeśli karta pokazuje zero, a klienci płacą kartą, kasa zapisuje wszystko jako gotówkę. Warto to poprawić w Subiekcie.",
        chart("hbar", [x[0] for x in rows], "zł", ("Sprzedaż netto", [x[2] for x in rows])),
        how="Sprzedaż i zysk są netto. Gotówka, karta i kwota do zapłaty później są brutto, tak jak na dokumencie.")


def punctuality(raw, today):
    people = {}
    for who, due, paid, left in raw:
        p = people.setdefault(who or "(nieznany)", {"ok": 0, "late": 0, "days": 0, "open": 0.0})
        if paid:
            delay = (paid - due).days
            p["late" if delay > 0 else "ok"] += 1
            p["days"] += max(delay, 0)
        elif due < today:
            p["late"] += 1
            p["days"] += (today - due).days
            p["open"] += float(left or 0)
    rows = [[n, p["ok"], p["late"], round(p["days"] / (p["ok"] + p["late"]), 1), round(p["open"], 2)]
            for n, p in people.items() if p["ok"] + p["late"]]
    rows.sort(key=lambda x: (-x[4], -x[3]))
    ok, late = sum(x[1] for x in rows), sum(x[2] for x in rows)
    return page(
        f"Na czas zapłacono {plural(ok, 'fakturę', 'faktury', 'faktur')}, po terminie lub wcale: {late}.",
        [kpi("Zapłacone na czas", ok, "", "Ostatnia wpłata nie później niż termin"),
         kpi("Po terminie", late, "", "Zapłacone z opóźnieniem albo wciąż otwarte"),
         kpi("Wciąż niezapłacone", sum(x[4] for x in rows), "zł", "Po terminie, z ostatnich 24 miesięcy")],
        cols(("Klient", None), ("Na czas", ""), ("Po terminie", ""), ("Średnie opóźnienie", "dni"), ("Niezapłacone", "zł")), rows,
        "Klientom z góry listy skróć termin albo sprzedawaj za gotówkę.",
        how="Faktury z odroczonym terminem z ostatnich 24 miesięcy. Wpłata, której nie rozliczono z fakturą w Subiekcie, "
            "wygląda tu jak brak zapłaty.")


def places(raw):
    rows = [[n, people, docs, round(float(net or 0), 2), round(float(profit or 0), 2)] for n, people, docs, net, profit in raw]
    rows.sort(key=lambda x: -x[3])
    if not rows:
        return page("Nie ma sprzedaży z danymi klienta.", [], [], [], "Wpisuj miejscowość w kartotece kontrahenta.")
    return page(
        f"Najwięcej kupują klienci z: {rows[0][0]} ({pl(rows[0][3])} w 12 miesięcy).",
        [kpi("Miejscowości", len(rows), "", "Z ostatnich 12 miesięcy"), kpi("Sprzedaż z adresem", sum(x[3] for x in rows), "zł", "Netto")],
        cols(("Miejscowość", None), ("Klientów", ""), ("Dokumentów", ""), ("Sprzedaż", "zł"), ("Zysk", "zł")), rows,
        "Tu, gdzie masz już kilku klientów, najłatwiej znaleźć następnych. Zaplanuj tam reklamę albo trasę dostaw.",
        chart("hbar", [x[0] for x in rows[:10]], "zł", ("Sprzedaż", [x[3] for x in rows[:10]])), CUSTOMER_NOTE)


MIN_DAYS = 14  # na tyle dni sprzedaży ma starczyć stan minimalny


def min_stock(data):
    minimum = {c[0]: float(c[3] or 0) for c in data[1]}
    rows = []
    for r, _, _ in _active(data):
        sold = float(r["sprzedane"])
        if sold < stock.MIN_SOLD:
            continue
        need, have = math.ceil(sold / 90 * MIN_DAYS), float(r["stan"])
        rows.append(["Poniżej minimum" if have < need else "Wystarczy", f"{r['symbol']} · {r['nazwa']}", r["dostawca"] or "—", sold, have,
                     minimum.get(r["symbol"], 0.0), need])
    rows.sort(key=lambda x: (x[0] != "Poniżej minimum", -x[3]))
    low, unset = sum(1 for x in rows if x[0] == "Poniżej minimum"), sum(1 for x in rows if not x[5])
    return page(
        f"Poniżej bezpiecznego stanu jest {plural(low, 'towar', 'towary', 'towarów')} z {len(rows)}, które się sprzedają.",
        [kpi("Poniżej minimum", low, "", f"Nie wystarczy na {MIN_DAYS} dni sprzedaży"),
         kpi("Bez minimum w Subiekcie", unset, "", "Subiekt nie ostrzeże, gdy zabraknie")],
        cols(("Stan", None), ("Towar", None), ("Dostawca", None), ("Sprzedane 90 dni", "szt."), ("Na stanie", "szt."),
             ("Minimum w Subiekcie", "szt."), ("Proponowane minimum", "szt.")), rows,
        "Przepisz proponowane minimum do kartoteki towaru. Kafelki tylko czytają bazę, więc same tego nie zmienią.",
        how=f"Proponowane minimum to średnia dzienna sprzedaż z 90 dni razy {MIN_DAYS} dni, zaokrąglona w górę. "
            f"Liczymy towary sprzedane co najmniej {stock.MIN_SOLD} razy.")


def losses(raw):
    goods = {}
    for name, typ, qty, value, last in raw:
        g = goods.setdefault(name, [0.0, 0.0, 0.0, 0.0, last])
        i = 0 if typ == 13 else 2
        g[i], g[i + 1], g[4] = g[i] + float(qty or 0), g[i + 1] + float(value or 0), max(g[4], last)
    rows = [[n, a, round(b, 2), c, round(d, 2), round(d - b, 2), last.strftime("%Y-%m-%d")] for n, (a, b, c, d, last) in goods.items()]
    rows.sort(key=lambda x: x[5])
    out, back = sum(x[2] for x in rows), sum(x[4] for x in rows)
    return page(
        f"W 12 miesięcy zdjęto ze stanu towar za {pl(out)}, a dopisano za {pl(back)}.",
        [kpi("Zdjęte ze stanu", out, "zł", "Rozchody wewnętrzne RW: braki, zniszczenia, zużycie"),
         kpi("Dopisane do stanu", back, "zł", "Przychody wewnętrzne PW: nadwyżki, towar bez faktury")],
        cols(("Towar", None), ("Zdjęte", "szt."), ("Zdjęte", "zł"), ("Dopisane", "szt."), ("Dopisane", "zł"), ("Różnica", "zł"),
             ("Ostatnio", None)), rows,
        "Towary z góry listy policz ręcznie. Powtarzające się braki to kradzież, zepsucie albo pomyłki na kasie.",
        how="Dokumenty RW i PW z Subiekta z ostatnich 12 miesięcy, razem z inwentaryzacją. Wartość według cen magazynowych.")


def cash_desk(raw, today):
    months = {}
    for year, month, typ, n, value in raw:
        months.setdefault((int(year), int(month)), {})[typ] = (n, float(value or 0))
    get = lambda m, typ: m.get(typ, (0, 0.0))
    rows = [[f"{y}-{mo:02d}", get(m, 17)[0], round(get(m, 17)[1], 2), get(m, 18)[0], round(get(m, 18)[1], 2),
             round(get(m, 17)[1] - get(m, 18)[1], 2)] for (y, mo), m in sorted(months.items())]
    paid_in, out = sum(x[2] for x in rows), sum(x[4] for x in rows)
    return page(
        f"Przez 12 miesięcy do kasy wpłynęło {pl(paid_in)}, a wyszło {pl(out)}.",
        [kpi("Wpłaty do kasy", paid_in, "zł", "Dokumenty KP, razem z paragonami"),
         kpi("Wypłaty z kasy", out, "zł", "Dokumenty KW, także gotówka oddana do banku"),
         kpi("Różnica", paid_in - out, "zł", "To nie jest zysk ani stan kasy")],
        cols(("Miesiąc", None), ("Wpłat", ""), ("Wpłaty", "zł"), ("Wypłat", ""), ("Wypłaty", "zł"), ("Różnica", "zł")), rows[::-1],
        "Porównaj różnicę z gotówką w szufladzie. Jeśli nie pasuje, brakuje dokumentów KW.",
        chart("bar", [x[0] for x in rows], "zł", ("Wpłaty", [x[2] for x in rows]), ("Wypłaty", [x[4] for x in rows])),
        how=f"Dokumenty kasowe z Subiekta do {today:%d.%m.%Y}. Wpłat na konto bankowe tu nie ma.")


def goods_in(raw):
    r = unbilled(raw)
    total, n = r["kpis"][1]["value"], len(r["rows"])
    r["lead"] = f"Przyjęć PZ bez faktury od dostawcy: {n}, na {pl(total)}."
    r["kpis"] = [kpi("Przyjęć bez faktury", n, "", "Towar jest, faktury nie wpisano"), kpi("Wartość netto", total, "zł", "Tyle towaru dotyczą")]
    r["columns"][3]["label"] = "Dostawca"
    r["todo"] = "Upomnij się o brakujące faktury. Bez nich nie odliczysz VAT, a koszt nie trafi do księgowości."
    return r


CATALOG = {
    "assortment": ("Asortyment", "Co rozwijać, co wycofać", "W co włożyć pieniądze, a z czego zrezygnować?", "idea", "assortment", False),
    "bestsellers": ("Asortyment", "Bestsellery po miesiącach", "Co sprzedaje się najlepiej, miesiąc po miesiącu?", "star", "months", False),
    "price_map": ("Asortyment", "Dobre i złe ceny", "Co ma dobrą cenę, a co sprzedajemy za tanio?", "tag", "assortment", False),
    "stock_return": ("Asortyment", "Zysk z włożonych pieniędzy", "Który towar najlepiej zarabia na siebie?", "wallet", "yearly", False),
    "newcomers": ("Asortyment", "Nowe towary", "Czy nowości się przyjęły?", "grid", "newcomers", False),
    "seasons": ("Asortyment", "Sezonowość", "W którym miesiącu co się sprzedaje?", "calendar", "seasons", False),
    "sales_time": ("Sprzedaż", "Sprzedaż w czasie", "Czy sprzedajemy więcej niż wcześniej?", "trend", "docs", True),
    "margin": ("Sprzedaż", "Marża i straty", "Na czym zarabiamy, a na czym tracimy?", "percent", "products", True),
    "by_group": ("Sprzedaż", "Grupy towarów", "Która grupa robi wynik?", "layers", "products", True),
    "sellers": ("Sprzedaż", "Sprzedawcy", "Kto ile sprzedaje?", "user", "docs", True),
    "weekdays": ("Sprzedaż", "Dni tygodnia", "Kiedy jest ruch?", "calendar", "docs", True),
    "hours": ("Sprzedaż", "Godziny ruchu", "O której jest największy ruch?", "clock", "hours", True),
    "documents": ("Sprzedaż", "Dokumenty i płatności", "Paragony czy faktury, gotówka czy przelew?", "pie", "documents", True),
    "basket": ("Sprzedaż", "Kupowane razem", "Co klienci biorą w parze?", "basket", "pairs", True),
    "order_plan": ("Towary", "Zamówienie na kolejny okres", "Co zamówić, żeby się sprzedało?", "basket", "orders", False),
    "prices": ("Towary", "Ceny do poprawy", "Gdzie cena sprzedaży jest za niska?", "percent", "cards", False),
    "audit": ("Towary", "Porządek w kartotece", "Czego brakuje w opisach towarów?", "alert", "cards", False),
    "suppliers": ("Towary", "Dostawcy", "U kogo kupujemy i ile?", "truck", "suppliers", True),
    "discounts": ("Sprzedaż", "Rabaty", "Ile oddajemy w rabatach?", "tag", "discounts", True),
    "returns": ("Sprzedaż", "Zwroty i korekty", "Co wraca i kto koryguje?", "cycle", "returns", True),
    "unbilled": ("Finanse", "WZ bez faktury", "Co wyszło bez dokumentu sprzedaży?", "out", "unbilled", True),
    "goods_in": ("Finanse", "Przyjęcia bez faktury", "Do których dostaw brakuje faktury?", "in", "goods_in", True),
    "cash_desk": ("Finanse", "Kasa: wpłaty i wypłaty", "Ile gotówki przeszło przez kasę?", "wallet", "cash", False),
    "punctuality": ("Klienci", "Kto płaci na czas", "Komu można dać termin?", "clock", "punctuality", False),
    "places": ("Klienci", "Skąd są klienci", "Z których miejscowości kupują?", "home", "places", False),
    "min_stock": ("Towary", "Stany minimalne", "Ile sztuk warto zawsze mieć?", "layers", "cards", False),
    "losses": ("Towary", "Braki i nadwyżki", "Co znika z magazynu?", "alert", "losses", False),
    "reorder": ("Towary", "Braki na półce", "Czego zaraz zabraknie?", "truck", "snapshot", False),
    "dead": ("Towary", "Martwy zapas", "Gdzie leżą zamrożone pieniądze?", "snow", "snapshot", False),
    "abc": ("Towary", "Analiza ABC", "Które towary są najważniejsze?", "star", "products", True),
    "rotation": ("Towary", "Rotacja i magazyn", "Jak szybko kręci się zapas?", "cycle", "snapshot", False),
    "price_changes": ("Towary", "Ceny zakupu", "Kto podniósł nam ceny?", "tag", "prices", False),
    "customers": ("Klienci", "Ranking klientów", "Kto kupuje najwięcej?", "users", "customers", False),
    "lost": ("Klienci", "Utraceni klienci", "Kto przestał kupować?", "alert", "customers", False),
    "segments": ("Klienci", "Segmenty", "Jakich mamy klientów?", "pie", "customers", False),
    "receivables": ("Finanse", "Należności", "Kto nam nie płaci?", "in", "settle", False),
    "payables": ("Finanse", "Zobowiązania", "Komu i ile jesteśmy winni?", "out", "settle", False),
    "cashflow": ("Finanse", "Płatności na 30 dni", "Czy starczy gotówki?", "wallet", "settle", False),
}


_ORDER = ["Asortyment", "Sprzedaż", "Towary", "Klienci", "Finanse"]
CATALOG = dict(sorted(CATALOG.items(), key=lambda kv: _ORDER.index(kv[1][0])))


GROUPED = ("seasons", "by_group", "rotation")  # raporty, w których kliknięcie grupy pokazuje jej towary


def build(key, data, today, p):
    """data: wynik zapytania odpowiadającego CATALOG[key][4]."""
    if p.get("group"):
        return {"seasons": lambda: seasons(data, today, "Towar"), "by_group": lambda: group_goods(data, p["group"]),
                "rotation": lambda: rotation(data, group=p["group"])}[key]()
    if key in ("sales_time", "weekdays", "sellers"):
        return globals()[key](data, p)
    if key in ("abc", "margin", "by_group", "basket", "price_changes", "discounts", "returns", "unbilled", "prices", "audit",
               "price_map", "stock_return", "hours", "documents", "places", "min_stock", "losses", "goods_in"):
        return globals()[key](data)
    if key == "suppliers":
        return suppliers(data, p)
    if key == "rotation":
        return rotation(data)
    if key == "order_plan":
        import orders  # orders korzysta z tego pliku
        return orders.plan(*data, today, p.get("cover", 7))
    return globals()[key](data, today)


MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień",
          "październik", "listopad", "grudzień"]


def history(years, today):
    """Ten miesiąc i całe lata obok siebie. Bieżący rok i miesiąc są niepełne (do dziś)."""
    if not years:
        return None
    month, until = MONTHS[today.month - 1], f"do {today:%d.%m}"
    labels, rows = [], []
    for i, (year, first, m_far, m_all, y_far, y_all) in enumerate(years):
        # pierwszy rok w bazie często zaczyna się w środku roku
        partial = i == 0 and (first.month, first.day) > (1, 7)
        labels.append(f"{year} (od {first:%d.%m})" if partial else str(year))
        rows.append([labels[-1], *(float(v or 0) for v in (m_far, m_all, y_far, y_all))])
    column = lambda n: [r[n] for r in rows]
    return {
        "charts": [
            {"title": f"{month.capitalize()} w kolejnych latach",
             **chart("bar", labels, "zł", (until.capitalize(), column(1)), ("Cały miesiąc", column(2)))},
            {"title": "Całe lata",
             **chart("bar", labels, "zł", (f"Od stycznia {until}", column(3)), ("Cały rok", column(4)))},
        ],
        "columns": cols(("Rok", None), (f"{month.capitalize()} {until}", "zł"), (f"Cały {month}", "zł"),
                        (f"Rok {until}", "zł"), ("Cały rok", "zł")),
        "rows": [[r[0], *(round(v, 2) for v in r[1:])] for r in reversed(rows)],
        "note": "Sprzedaż netto. W bieżącym roku „cały” oznacza to, co sprzedano do dziś.",
        "lead": (f"Ten {month} wobec roku {years[-2][0]} (te same dni): {trend(float(years[-1][2] or 0), float(years[-2][2] or 0))}."
                 if len(years) > 1 else ""),
    }


def running(docs, start, today):
    """Sprzedaż narastająco, dzień po dniu: ten miesiąc do dziś i cały poprzedni."""
    last = (start - dt.timedelta(days=1)).replace(day=1)
    sums = {start: [0.0] * 31, last: [0.0] * 31}
    for r in docs:
        month = r[1].replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if month in sums:
            sums[month][r[1].day - 1] += float(r[4] or 0)
    pile = lambda values: [round(sum(values[:i + 1]), 2) for i in range(len(values))]
    length = (start - last).days
    return chart_none(chart("line", [str(i + 1) for i in range(31)], "zł",
                            (MONTHS[start.month - 1].capitalize(), pile(sums[start])), (MONTHS[last.month - 1].capitalize(), pile(sums[last]))),
                      today.day, length)


def chart_none(c, *lengths):
    """Ucina serie po podanej liczbie punktów (dalsze dni jeszcze nie nadeszły albo ich nie było)."""
    for s, n in zip(c["series"], lengths):
        s["values"] = [v if i < n else None for i, v in enumerate(s["values"])]
    return c


def overview(docs, snapshot, settlements, years, mix, today):
    """Pulpit właściciela: ten miesiąc do dziś wobec tych samych dni poprzedniego, plus sprawy do zrobienia."""
    start = today.replace(day=1)
    p = periods(start, today, "prev")
    result = sales_time(docs, p)
    result["rows"], result["columns"], result["todo"] = [], [], ""
    now = result["kpis"]
    result["lead"] = (f"Od 1 do {today:%d.%m}: sprzedaż netto {pl(now[0]['value'])}, zysk {pl(now[1]['value'])}. "
                      f"To {trend(now[0]['value'], _totals(_split(docs, 1, p)[1])['net'])} (te same dni poprzedniego miesiąca).")
    todos = []

    def add(key, value, text, how):
        section, name, question, icon = CATALOG[key][:4]
        todos.append({"report": key, "title": name, "value": value, "text": text, "icon": icon,
                      "section": section, "how": how})

    order = reorder(snapshot, today)
    empty = int(order["kpis"][1]["value"])
    add("reorder", plural(empty, "towar", "towary", "towarów"), "brakuje na półce, a się sprzedaje.",
        f"Stan 0, a w 90 dni sprzedane co najmniej {stock.MIN_SOLD} szt.")
    frozen = dead(snapshot, today)
    add("dead", pl(frozen["kpis"][0]["value"]), "leży w towarze bez ruchu od 3 miesięcy.",
        f"{plural(int(frozen['kpis'][1]['value']), 'towar', 'towary', 'towarów')} na stanie bez sprzedaży i zakupu. "
        "Stan razy cena zakupu.")
    month = [r for r in docs if start <= r[1] < p["end"]]
    losses = [float(r[5] or 0) - float(r[4] or 0) for r in month if float(r[5] or 0) > float(r[4] or 0) > 0]
    add("margin", str(len(losses)), "transakcji w tym miesiącu sprzedano poniżej kosztu.",
        f"Łącznie zabrakło {pl(sum(losses))} do ceny zakupu.")
    owed = receivables(settlements, today)
    add("receivables", pl(owed["kpis"][1]["value"]), "od klientów po terminie (z ostatniego roku).",
        f"Starszych, nierozliczonych pozycji jest jeszcze na {pl(owed['kpis'][2]['value'])}. Liczone z rozrachunków Subiekta.")
    counts = {k["label"]: int(k["value"]) for k in assortment(mix, today)["kpis"]}
    add("assortment", plural(counts.get("Inwestuj", 0), "towar", "towary", "towarów"), "warto rozwijać: sprzedają się lepiej niż rok temu.",
        f"Do wycofania: {counts.get('Wycofaj', 0)}. Spada sprzedaż: {counts.get('Spada', 0)}.")
    margins = [_totals(part)["margin"] for part in _split(docs, 1, p)]
    result["kpis"].append(kpi("Marża", margins[0], "%", f"Tyle zysku z każdych 100 zł. Te same dni miesiąc wcześniej: {pl(margins[1], '%')}"))
    span = f"1–{today:%d.%m}"
    for k in result["kpis"]:  # żeby było widać, że to liczby z tego miesiąca
        k["label"] += f" ({span})"
    result["todos"] = todos
    result["history"] = history(years, today)
    result["hero"] = running(docs, start, today)
    result["chart"] = None  # dzienny wykres jest w raporcie „Sprzedaż w czasie”, tu ważniejsze są lata
    return result
