"""Raporty magazynowe: jedno zapytanie (stan na dziś), reszta liczona w Pythonie.

Wartość zapasu = stan × ostatnia cena zakupu netto. To szacunek: partie w dok_MagRuch nie zgadzają się ze stanem.
"""
import datetime as dt
import math


def snapshot_sql(since, sales_types, purchase_types):
    """Jeden wiersz na towar, który ma stan albo sprzedał się od daty `since`."""
    if not sales_types or not purchase_types:
        raise ValueError("Ustaw typy dokumentów sprzedaży i zakupu w config.ini.")
    marks = lambda types: ",".join("?" * len(types))
    join = "dok__Dokument d JOIN dok_Pozycja p ON COALESCE(p.ob_DokHanId, p.ob_DokMagId) = d.dok_Id"
    # cena zakupu zostaje także od wykluczonej firmy, inaczej towar straciłby wartość
    sql = f"""
        WITH stan AS (
            SELECT st_TowId, SUM(st_Stan) AS stan, SUM(st_StanRez) AS rez FROM tw_Stan GROUP BY st_TowId
        ), sp AS (
            SELECT p.ob_TowId,
                   SUM(CASE WHEN d.dok_DataWyst >= ? THEN p.ob_IloscMag * ISNULL(p.ob_Znak, 1) ELSE 0 END) AS sprzedane,
                   MAX(CASE WHEN ISNULL(p.ob_Znak, 1) = 1 THEN d.dok_DataWyst END) AS ostatnia
            FROM {join}
            WHERE d.dok_Typ IN ({marks(sales_types)}) AND d.dok_Status <> 0
            GROUP BY p.ob_TowId
        ), zak AS (
            SELECT p.ob_TowId, d.dok_DataWyst AS data, d.dok_PlatnikId AS dostawca,
                   p.ob_WartNetto / p.ob_IloscMag AS cena,
                   ROW_NUMBER() OVER (PARTITION BY p.ob_TowId ORDER BY d.dok_DataWyst DESC, d.dok_Id DESC) AS nr
            FROM {join.replace('dok__Dokument d', 'dok__Dokument /*wszystkie*/ d')}
            WHERE d.dok_Typ IN ({marks(purchase_types)}) AND d.dok_Status <> 0
              AND p.ob_IloscMag > 0 AND p.ob_WartNetto > 0 AND ISNULL(p.ob_Znak, 1) = 1
        )
        SELECT t.tw_Symbol, t.tw_Nazwa, ISNULL(g.grt_Nazwa, '(bez grupy)'),
               ISNULL(stan.stan, 0), ISNULL(stan.rez, 0), ISNULL(sp.sprzedane, 0), sp.ostatnia,
               zak.data, zak.cena,
               (SELECT TOP 1 a.adr_Nazwa FROM adr__Ewid a WHERE a.adr_IdObiektu = zak.dostawca AND a.adr_TypAdresu = 1)
        FROM tw__Towar t
        LEFT JOIN stan ON stan.st_TowId = t.tw_Id
        LEFT JOIN sp ON sp.ob_TowId = t.tw_Id
        LEFT JOIN zak ON zak.ob_TowId = t.tw_Id AND zak.nr = 1
        LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa
        WHERE t.tw_Rodzaj = 1 AND (stan.stan > 0 OR sp.sprzedane > 0)
    """
    return sql, [since, *sales_types, *purchase_types]


FIELDS = ("symbol", "nazwa", "grupa", "stan", "rez", "sprzedane", "ostatnia_sprzedaz",
          "ostatni_zakup", "cena", "dostawca")


def _value(r, qty):
    return qty * float(r["cena"] or 0)


def _day(value):
    return value.strftime("%Y-%m-%d") if value else None


def idle(items, today, days, cover):
    """Zalegający: ma stan, brak sprzedaży od `days` dni i nie był w tym czasie kupowany."""
    limit = today - dt.timedelta(days=days)
    rows = []
    for r in items:
        if r["stan"] <= 0 or any(d and d >= limit for d in (r["ostatnia_sprzedaz"], r["ostatni_zakup"])):
            continue
        rows.append([f"{r['symbol']} · {r['nazwa']}", float(r["stan"]), round(_value(r, float(r["stan"])), 2),
                     _day(r["ostatnia_sprzedaz"]), _day(r["ostatni_zakup"]), r["dostawca"]])
    rows.sort(key=lambda x: -x[2])
    return rows


MIN_SOLD = 3  # sprzedany raz czy dwa to nie jest towar do stałego uzupełniania


def order(items, today, days, cover):
    """Co zamówić: przy sprzedaży z ostatnich `days` dni zapas nie starczy na `cover` dni."""
    rows = []
    for r in items:
        sold, free = float(r["sprzedane"]), max(float(r["stan"]) - float(r["rez"]), 0)
        # shortcut: kaucję poznajemy po nazwie; osobne ustawienie, gdy ktoś nazwie ją inaczej
        if sold < MIN_SOLD or "KAUCJA" in str(r["nazwa"]).upper():
            continue
        per_day = sold / days
        need = math.ceil(round(per_day * cover - free, 6))
        if need <= 0:
            continue
        rows.append([f"{r['symbol']} · {r['nazwa']}", r["dostawca"], free, sold, math.floor(free / per_day),
                     need, round(_value(r, need), 2)])
    rows.sort(key=lambda x: (x[4], -x[3]))  # najpierw to, co się kończy i dobrze schodzi
    return rows


def groups(items, today, days, cover):
    """Zapas według grup towarów."""
    out = {}
    for r in items:
        if r["stan"] <= 0:
            continue
        g = out.setdefault(r["grupa"], [r["grupa"], 0, 0.0, 0.0])
        g[1] += 1
        g[2] += float(r["stan"])
        g[3] += _value(r, float(r["stan"]))
    return sorted(([n, c, round(q, 2), round(v, 2)] for n, c, q, v in out.values()), key=lambda x: -x[3])


# klucz: (etykieta, funkcja, kolumny [(nazwa, jednostka)], indeks sumowanej kolumny)
REPORTS = {
    "zalegajace": ("Zalegający towar", idle,
                   [("Towar", None), ("Stan", "szt."), ("Wartość", "zł"), ("Ostatnia sprzedaż", None),
                    ("Ostatni zakup", None), ("Dostawca", None)], 2),
    "zamowienia": ("Co zamówić", order,
                   [("Towar", None), ("Dostawca", None), ("Wolny stan", "szt."), ("Sprzedane", "szt."),
                    ("Starczy na dni", ""), ("Zamówić", "szt."), ("Wartość", "zł")], 6),
    "zapas": ("Wartość zapasu (grupy)", groups,
              [("Grupa", None), ("Towarów", ""), ("Ilość", "szt."), ("Wartość", "zł")], 3),
}


def report(key, raw_rows, today, days, cover, text, limit):
    label, fn, columns, total_col = REPORTS[key]
    items = [dict(zip(FIELDS, row)) for row in raw_rows]
    text = text.strip().lower()
    if text:
        items = [r for r in items if text in f"{r['symbol']} {r['nazwa']}".lower()]
    rows = fn(items, today, days, cover)
    n = sum(1 for r in items if r["stan"] > 0 and not r["cena"])
    return {
        "columns": [{"label": n, "unit": u} for n, u in columns],
        "rows": rows[:limit],
        "count": len(rows),
        "total": round(sum(x[total_col] for x in rows), 2),  # suma wszystkich, nie tylko pokazanych
        "note": "wg ostatniej ceny zakupu" + (f" · {n} towarów bez ceny zakupu liczonych jako 0 zł" if n else ""),
    }
