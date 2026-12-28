"""Kreator raportów: użytkownik wybiera wiersze, liczby i filtry, my składamy SQL z listy dozwolonych pól.

Z bazy bierzemy tylko sumy; marża, średnia, porównania i układ "obok siebie" liczą się w Pythonie.
"""
import datetime as dt

import query

# klucz: (etykieta, SQL wartości, GROUP BY, JOIN, czy oś czasu)
_GROUP = "LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa"
_CLIENT = "LEFT JOIN adr__Ewid a ON a.adr_IdObiektu = d.dok_PlatnikId AND a.adr_TypAdresu = 1"
_QUARTER = "CONVERT(varchar(4), YEAR(d.dok_DataWyst)) + ' kw. ' + CONVERT(varchar(1), DATEPART(QUARTER, d.dok_DataWyst))"
_YEAR = "CONVERT(varchar(4), YEAR(d.dok_DataWyst))"
_DOCTYPE = ("CASE d.dok_Typ WHEN 1 THEN 'Faktura zakupu' WHEN 2 THEN 'Faktura' WHEN 5 THEN 'Korekta zakupu' "
            "WHEN 6 THEN 'Korekta sprzedaży' WHEN 10 THEN 'Przyjęcie PZ' WHEN 11 THEN 'Wydanie WZ' "
            "WHEN 14 THEN 'Zwrot' WHEN 21 THEN 'Paragon' ELSE 'Inny' END")

DIMENSIONS = {k: (v[0], v[1], v[2], v[3], v[4]) for k, v in query.DIMENSIONS.items() if k != "brak"}
DIMENSIONS.update({
    "kwartal": ("Kwartał", _QUARTER, _QUARTER, "", True),
    "rok": ("Rok", _YEAR, _YEAR, "", True),
    "typ": ("Rodzaj dokumentu", _DOCTYPE, _DOCTYPE, "", False),
    "dokument": ("Numer dokumentu", "MAX(d.dok_NrPelny)", "d.dok_Id", "", False),
})
# obok siebie można rozłożyć tylko coś, co ma kilka wartości
ACROSS = ["miesiac", "kwartal", "rok", "dzien_tyg", "sprzedawca", "typ"]

# klucz: (etykieta, jednostka, sprzedaż?, zakupy?)
MEASURES = {
    "netto": ("Wartość netto", "zł", True, True),
    "brutto": ("Wartość brutto", "zł", True, True),
    "ilosc": ("Ilość", "szt.", True, True),
    "dokumenty": ("Liczba dokumentów", "", True, True),
    "srednia": ("Średnia na dokument", "zł", True, True),
    "zysk": ("Zysk", "zł", True, False),
    "marza": ("Marża", "%", True, False),
    "koszt": ("Koszt towaru", "zł", True, False),
    "rabat": ("Udzielony rabat", "zł", True, False),
}
ADDITIVE = ("netto", "brutto", "ilosc", "zysk", "koszt", "rabat")
MAX_GROUPS = 50000
MAX_COLUMNS = 24

_DISCOUNT = ("CASE WHEN p.ob_Rabat > 0 AND p.ob_Rabat < 100 THEN "
             f"({query.QTY}) * (p.ob_CenaNetto / (1 - p.ob_Rabat / 100.0) - p.ob_CenaNetto) ELSE 0 END")
_SUMS = [f"SUM({query.NET})", f"SUM({query.GROSS})", f"SUM({query.COST})", f"SUM({query.QTY})",
         "COUNT(DISTINCT d.dok_Id)", f"SUM({_DISCOUNT})"]


def _like(text):
    return "%" + text.replace("[", "[[]").replace("%", "[%]").replace("_", "[_]") + "%"


def clean(spec):
    """Sprawdza definicję raportu i zostawia tylko znane pola (tę samą rzecz zapisujemy na dysk)."""
    if not isinstance(spec, dict):
        raise ValueError("Niepoprawna definicja raportu.")
    source = spec.get("source")
    if source not in ("sprzedaz", "zakupy"):
        raise ValueError("Wybierz: sprzedaż albo zakupy.")
    rows = [r for r in spec.get("rows") or [] if r]
    if not 1 <= len(rows) <= 3 or len(set(rows)) != len(rows) or any(r not in DIMENSIONS for r in rows):
        raise ValueError("Wybierz od jednego do trzech różnych podziałów na wiersze.")
    column = 2 if source == "sprzedaz" else 3
    measures = [m for m in spec.get("measures") or [] if m in MEASURES and MEASURES[m][column]]
    if not measures:
        raise ValueError("Zaznacz przynajmniej jedną liczbę do pokazania.")
    across = spec.get("across") or ""
    if across and (across not in ACROSS or across in rows):
        raise ValueError("Kolumny obok siebie muszą być inne niż wiersze.")
    out = {"source": source, "rows": rows, "measures": measures, "across": across,
           "compare": spec.get("compare") if spec.get("compare") in ("prev", "year") else "",
           "chart": spec.get("chart") if spec.get("chart") in ("bar", "hbar", "line", "doughnut") else "",
           "ascending": bool(spec.get("ascending")), "below_cost": bool(spec.get("below_cost"))}
    for key in ("name", "product", "group", "client", "seller"):
        out[key] = str(spec.get(key) or "").strip()[:80]
    try:
        out["weekday"] = int(spec["weekday"]) if str(spec.get("weekday") or "") != "" else ""
        out["minimum"] = float(str(spec["minimum"]).replace(",", ".")) if str(spec.get("minimum") or "") != "" else ""
        out["limit"] = max(1, min(int(spec.get("limit") or 500), 5000))
    except (TypeError, ValueError):
        raise ValueError("Dzień tygodnia, próg i liczba wierszy muszą być liczbami.")
    return out


def sql(spec, start, end, types):
    """spec po clean(); end jest wyłącznie. Zwraca (sql, params)."""
    if not types:
        raise ValueError("Ustaw typy dokumentów sprzedaży i zakupu w Ustawieniach.")
    dims = spec["rows"] + ([spec["across"]] if spec["across"] else [])
    select = [DIMENSIONS[d][1] for d in dims]
    group = [DIMENSIONS[d][2] for d in dims]
    joins = {DIMENSIONS[d][3] for d in dims if DIMENSIONS[d][3]}
    where = [f"d.dok_Typ IN ({','.join('?' * len(types))})", "d.dok_Status <> 0",
             "d.dok_DataWyst >= ?", "d.dok_DataWyst < ?"]
    params = [*types, start, end]
    if spec["product"]:
        where.append("(t.tw_Nazwa LIKE ? OR t.tw_Symbol LIKE ?)")
        params += [_like(spec["product"])] * 2
    if spec["group"]:
        joins.add(_GROUP)
        where.append("ISNULL(g.grt_Nazwa, '(bez grupy)') = ?")
        params.append(spec["group"])
    if spec["client"]:
        joins.add(_CLIENT)
        where.append("a.adr_Nazwa LIKE ?")
        params.append(_like(spec["client"]))
    if spec["seller"]:
        where.append("d.dok_Wystawil = ?")
        params.append(spec["seller"])
    if spec["weekday"] != "":
        where.append(f"{query._WEEKDAY} = ?")
        params.append(spec["weekday"])
    if spec["below_cost"] and spec["source"] == "sprzedaz":
        where.append("ISNULL(p.ob_Znak, 1) = 1 AND p.ob_WartMag > 0 AND p.ob_WartNetto < p.ob_WartMag")
    text = (f"SELECT TOP ({MAX_GROUPS}) {', '.join(select + _SUMS)} FROM dok__Dokument d "
            "JOIN dok_Pozycja p ON COALESCE(p.ob_DokHanId, p.ob_DokMagId) = d.dok_Id "
            "LEFT JOIN tw__Towar t ON t.tw_Id = p.ob_TowId "
            f"{' '.join(sorted(joins))} WHERE {' AND '.join(where)} GROUP BY {', '.join(group)} "
            f"ORDER BY SUM({query.NET}) DESC")
    return text, params


def _add(total, sums):
    for i, v in enumerate(sums):
        total[i] += float(v or 0)


def _value(sums, measure):
    net, gross, cost, qty, docs, discount = sums
    return {"netto": net, "brutto": gross, "koszt": cost, "ilosc": qty, "dokumenty": docs, "rabat": discount,
            "zysk": net - cost, "marza": (net - cost) * 100 / net if net else 0,
            "srednia": net / docs if docs else 0}[measure]


def _group(raw, size, across):
    """{klucz wiersza: ({kolumna: sumy}, sumy razem)}"""
    out = {}
    for row in raw:
        key = tuple("(brak)" if v is None else v for v in row[:size])
        column = row[size] if across else None
        sums = row[size + (1 if across else 0):]
        cells, total = out.setdefault(key, ({}, [0.0] * 6))
        _add(cells.setdefault(column, [0.0] * 6), sums)
        _add(total, sums)
    return out


WEEK = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]


def _label(dim, value):
    return WEEK[value] if dim == "dzien_tyg" and isinstance(value, int) else value


def table(spec, raw, before_raw=None):
    """Z wierszy z bazy robi stronę raportu (ten sam kształt co gotowe raporty)."""
    dims, across, measures = spec["rows"], spec["across"], spec["measures"]
    first = measures[0]
    unit = MEASURES[first][1]
    now = _group(raw, len(dims), across)
    before = _group(before_raw or [], len(dims), across)
    keys = list(now)
    if spec["minimum"] != "":
        keys = [k for k in keys if _value(now[k][1], first) >= spec["minimum"]]
    if DIMENSIONS[dims[0]][4]:  # czas układamy po kolei, resztę od największych
        keys.sort(key=lambda k: tuple(str(x) if not isinstance(x, int) else f"{x:02d}" for x in k))
    else:
        keys.sort(key=lambda k: _value(now[k][1], first), reverse=not spec["ascending"])
    shown = keys[:spec["limit"]]

    columns = [{"label": DIMENSIONS[d][0], "unit": None} for d in dims]
    spread = []
    if across:
        spread = sorted({c for cells, _ in now.values() for c in cells}, key=lambda c: (c is None, c))[-MAX_COLUMNS:]
        columns += [{"label": str(_label(across, c)), "unit": unit} for c in spread]
    columns += [{"label": MEASURES[m][0] + (" razem" if across else ""), "unit": MEASURES[m][1]} for m in measures]
    if spec["compare"]:
        columns += [{"label": "Wcześniej", "unit": unit}, {"label": "Zmiana", "unit": "%"}]

    rows = []
    for k in shown:
        cells, total = now[k]
        line = [_label(d, v) for d, v in zip(dims, k)]
        line += [round(_value(cells[c], first), 2) if c in cells else None for c in spread]
        line += [round(_value(total, m), 2) for m in measures]
        if spec["compare"]:
            old = _value(before[k][1], first) if k in before else 0
            new = _value(total, first)
            line += [round(old, 2), round((new - old) * 100 / abs(old), 1) if old else None]
        rows.append(line)

    grand, grand_before = [0.0] * 6, [0.0] * 6
    for k in keys:
        _add(grand, now[k][1])
    for _, total in before.values():
        _add(grand_before, total)
    kpis = []
    for m in measures:
        if m in ADDITIVE or m == "marza":
            k = {"label": MEASURES[m][0], "value": round(_value(grand, m), 2), "unit": MEASURES[m][1], "help": "Razem dla wybranych filtrów"}
            if spec["compare"] and spec["minimum"] == "":
                old = _value(grand_before, m)
                k["delta"], k["good"] = (round((k["value"] - old) * 100 / abs(old), 1) if old else None), "up"
            kpis.append(k)

    chart = None
    if spec["chart"] and rows:
        at = len(dims) + len(spread)
        part = rows[:30]
        chart = {"kind": spec["chart"], "unit": unit,
                 "labels": [" · ".join(str(v) for v in r[:len(dims)])[:40] for r in part],
                 "series": [{"label": MEASURES[first][0], "values": [r[at] for r in part]}]}
        if spec["chart"] == "doughnut":
            chart["labels"], chart["series"][0]["values"] = chart["labels"][:5], chart["series"][0]["values"][:5]

    note = ""
    if len(raw) >= MAX_GROUPS:
        note = "Danych jest więcej niż mieści raport. Zawęź okres albo dodaj filtr."
    elif len(keys) > len(shown):
        note = f"Pokazano {len(shown)} z {len(keys)} wierszy. Sumy u góry obejmują wszystkie."
    name = spec["name"] or f"{MEASURES[first][0]} wg: {', '.join(DIMENSIONS[d][0].lower() for d in dims)}"
    return {"lead": f"{name}: {len(keys)} pozycji." if rows else "Dla tych ustawień nie ma danych.",
            "kpis": kpis, "chart": chart, "columns": columns, "rows": rows, "todo": "", "note": note, "how": ""}


def previous(start, end, compare):
    """Zakres do porównania; 364 dni zachowują dni tygodnia."""
    back = dt.timedelta(days=364) if compare == "year" else end - start
    return start - back, end - back
