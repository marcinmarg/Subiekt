"""Rozrachunki: otwarte należności i zobowiązania na dziś.

nz__Finanse: typ 39 = należność, 40 = zobowiązanie, nzf_Wartosc = pozostało do zapłaty
(sprawdzone: równa się kwocie pierwotnej minus spłaty z nz_FinanseSplata).
"""

# nzf_IdObiektu -> kontrahent; kwoty w walucie obcej przeliczone po kursie dokumentu
SQL = """
    SELECT f.nzf_Typ, f.nzf_IdObiektu, a.adr_Nazwa, f.nzf_NumerPelny, f.nzf_Data, f.nzf_TerminPlatnosci,
           f.nzf_Wartosc,
           CASE WHEN EXISTS (SELECT 1 FROM nz_FinanseSplata s
                             WHERE s.nzs_IdDlugu = f.nzf_Id OR s.nzs_IdSplaty = f.nzf_Id) THEN 1 ELSE 0 END
    FROM nz__Finanse f
    LEFT JOIN adr__Ewid a ON a.adr_IdObiektu = f.nzf_IdObiektu AND a.adr_TypAdresu = 1
    WHERE f.nzf_Typ IN (39, 40) AND f.nzf_Wartosc <> 0
"""
FIELDS = ("typ", "kontrahent_id", "kontrahent", "dokument", "data", "termin", "kwota", "czesciowo")


def _late(r, today):
    """Dni po terminie; 0 gdy termin jeszcze nie minął."""
    return max((today - (r["termin"] or r["data"])).days, 0)


def _by_contractor(items, today, typ):
    out = {}
    for r in items:
        if r["typ"] != typ:
            continue
        row = out.setdefault(r["kontrahent_id"], [r["kontrahent"] or "(brak nazwy)", 0.0, 0.0, 0.0, 0.0, 0.0, None])
        amount, late = float(r["kwota"]), _late(r, today)
        row[1] += amount
        if late:
            row[2] += amount
            row[3 if late <= 30 else 4 if late <= 90 else 5] += amount
            term = (r["termin"] or r["data"]).strftime("%Y-%m-%d")
            row[6] = min(row[6] or term, term)
    rows = [[n, *(round(v, 2) for v in amounts), oldest] for n, *amounts, oldest in out.values()]
    rows.sort(key=lambda x: -x[1])
    return rows


def receivables(items, today):
    return _by_contractor(items, today, 39)


def payables(items, today):
    return _by_contractor(items, today, 40)


def overdue(items, today):
    rows = [[r["dokument"], r["kontrahent"], r["data"].strftime("%Y-%m-%d"),
             (r["termin"] or r["data"]).strftime("%Y-%m-%d"), _late(r, today), round(float(r["kwota"]), 2)]
            for r in items if r["typ"] == 39 and _late(r, today) > 0]
    rows.sort(key=lambda x: -x[5])
    return rows


_AGING = [("Kontrahent", None), ("Do zapłaty", "zł"), ("W tym po terminie", "zł"), ("1–30 dni", "zł"),
          ("31–90 dni", "zł"), ("Ponad 90 dni", "zł"), ("Najstarszy termin", None)]

# klucz: (etykieta, funkcja, kolumny, indeks sumowanej kolumny, typ rozrachunku)
REPORTS = {
    "naleznosci": ("Należności wg klientów", receivables, _AGING, 1, 39),
    "przeterminowane": ("Faktury po terminie", overdue,
                        [("Dokument", None), ("Kontrahent", None), ("Data", None), ("Termin", None),
                         ("Dni po terminie", ""), ("Kwota", "zł")], 5, 39),
    "zobowiazania": ("Zobowiązania wg dostawców", payables, _AGING, 1, 40),
}


def report(key, raw_rows, today, text, limit):
    _, fn, columns, total_col, typ = REPORTS[key]
    items = [dict(zip(FIELDS, row)) for row in raw_rows]
    text = text.strip().lower()
    if text:
        items = [r for r in items if text in (r["kontrahent"] or "").lower()]
    rows = fn(items, today)
    own = [r for r in items if r["typ"] == typ]
    unpaid = sum(1 for r in own if not r["czesciowo"])
    note = "wg wpłat w Subiekcie"
    if own:
        note += f" · {round(unpaid * 100 / len(own))}% bez żadnej wpłaty"
    return {
        "columns": [{"label": n, "unit": u} for n, u in columns],
        "rows": rows[:limit],
        "count": len(rows),
        "total": round(sum(x[total_col] for x in rows), 2),
        "note": note,
    }
