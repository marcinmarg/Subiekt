"""Buduje SQL dla kafelka wyłącznie z listy dozwolonych pól. Tekst użytkownika idzie tylko jako parametr."""
import datetime as dt

QTY = "p.ob_Ilosc * ISNULL(p.ob_Znak, 1)"
NET = "p.ob_WartNetto * ISNULL(p.ob_Znak, 1)"
GROSS = "p.ob_WartBrutto * ISNULL(p.ob_Znak, 1)"
COST = "ISNULL(p.ob_WartMag, 0) * ISNULL(p.ob_Znak, 1)"
PROFIT = "(p.ob_WartNetto - ISNULL(p.ob_WartMag, 0)) * ISNULL(p.ob_Znak, 1)"

# klucz: (etykieta, jednostka, SQL)
MEASURES = {
    "netto": ("Sprzedaż netto", "zł", f"SUM({NET})"),
    "brutto": ("Sprzedaż brutto", "zł", f"SUM({GROSS})"),
    "zysk": ("Zysk", "zł", f"SUM({PROFIT})"),
    "marza": ("Marża", "%", f"SUM({PROFIT}) * 100.0 / NULLIF(SUM({NET}), 0)"),
    "koszt": ("Koszt towaru", "zł", f"SUM({COST})"),
    "ilosc": ("Ilość", "szt.", f"SUM({QTY})"),
    "dokumenty": ("Liczba dokumentów", "", "COUNT(DISTINCT d.dok_Id)"),
    "srednia": ("Średnia wartość dokumentu netto", "zł", f"SUM({NET}) / NULLIF(COUNT(DISTINCT d.dok_Id), 0)"),
}

PURCHASE_MEASURES = {
    "zakupy": ("Zakupy netto", "zł", f"SUM({NET})"),
    "zakupy_ilosc": ("Kupiona ilość", "szt.", f"SUM({QTY})"),
    "zakupy_dok": ("Liczba dokumentów zakupu", "", "COUNT(DISTINCT d.dok_Id)"),
}

_GROUP_JOIN = "LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa"
_CLIENT_JOIN = "LEFT JOIN adr__Ewid a ON a.adr_IdObiektu = d.dok_PlatnikId AND a.adr_TypAdresu = 1"
_DAY = "CONVERT(varchar(10), d.dok_DataWyst, 120)"
_MONTH = "CONVERT(varchar(7), d.dok_DataWyst, 120)"
# 1900-01-01 to poniedziałek, więc wynik nie zależy od ustawień języka serwera
_WEEKDAY = "DATEDIFF(DAY, '19000101', d.dok_DataWyst) % 7"

# klucz: (etykieta, SQL wartości, GROUP BY, JOIN, czy oś czasu)
DIMENSIONS = {
    "brak": ("— jedna liczba —", None, None, "", False),
    "towar": ("Towar", "ISNULL(MAX(t.tw_Symbol + ' · ' + t.tw_Nazwa), '(pozycje bez kartoteki)')", "t.tw_Id", "", False),
    "grupa": ("Grupa towarów", "ISNULL(g.grt_Nazwa, '(bez grupy)')", "g.grt_Nazwa", _GROUP_JOIN, False),
    "klient": ("Klient / dostawca", "ISNULL(MAX(a.adr_Nazwa), '(brak)')", "d.dok_PlatnikId", _CLIENT_JOIN, False),
    "sprzedawca": ("Sprzedawca", "d.dok_Wystawil", "d.dok_Wystawil", "", False),
    "dzien": ("Dzień", _DAY, _DAY, "", True),
    "miesiac": ("Miesiąc", _MONTH, _MONTH, "", True),
    "dzien_tyg": ("Dzień tygodnia", _WEEKDAY, _WEEKDAY, "", True),
}

VIEWS = {"liczba": "Liczba", "tabela": "Tabela", "slupki": "Słupki", "linia": "Linia"}
MAX_LIMIT = 5000


def parse_date(text):
    try:
        return dt.datetime.strptime(str(text), "%Y-%m-%d")
    except ValueError:
        raise ValueError("Podaj datę w formacie RRRR-MM-DD.")


def build(spec, date_from, date_to, sales_types, purchase_types=()):
    """Zwraca (sql, params). date_to jest włącznie."""
    key = spec.get("measure")
    buying = key in PURCHASE_MEASURES
    measure = PURCHASE_MEASURES.get(key) if buying else MEASURES.get(key)
    types = list(purchase_types if buying else sales_types)
    dim = DIMENSIONS.get(spec.get("dimension"))
    if measure is None or dim is None:
        raise ValueError("Nieznana miara albo podział.")
    if not types:
        raise ValueError("Brak typów dokumentów w config.ini (sekcje [sales] i [purchases], doc_types).")
    start, end = parse_date(date_from), parse_date(date_to) + dt.timedelta(days=1)
    if start >= end:
        raise ValueError("Data 'od' musi być nie późniejsza niż 'do'.")
    try:
        limit = max(1, min(int(spec.get("limit") or 20), MAX_LIMIT))
    except (TypeError, ValueError):
        raise ValueError("Limit musi być liczbą.")

    _, value_sql, group_sql, join, is_time = dim
    joins = [join] if join else []
    where = [f"d.dok_Typ IN ({','.join('?' * len(types))})", "d.dok_Status <> 0",
             "d.dok_DataWyst >= ?", "d.dok_DataWyst < ?"]
    params = [*types, start, end]

    text = str(spec.get("text") or "").strip()[:100]
    if text:
        where.append("(t.tw_Nazwa LIKE ? OR t.tw_Symbol LIKE ?)")
        like = "%" + text.replace("[", "[[]").replace("%", "[%]").replace("_", "[_]") + "%"
        params += [like, like]
    if spec.get("below_cost") and not buying:
        where.append("ISNULL(p.ob_Znak, 1) = 1 AND p.ob_WartMag > 0 AND p.ob_WartNetto < p.ob_WartMag")

    select = f"{measure[2]} AS wartosc"
    top, tail = "", ""
    if value_sql:
        select = f"{value_sql} AS nazwa, {select}"
        tail = f"GROUP BY {group_sql} "
        if is_time:  # czas zawsze w całości i po kolei
            top, order = f"TOP ({MAX_LIMIT}) ", f"{group_sql} DESC"
        else:
            top, order = f"TOP ({limit}) ", "wartosc " + ("ASC" if spec.get("ascending") else "DESC")
        tail += f"ORDER BY {order}"

    sql = (f"SELECT {top}{select} FROM dok__Dokument d "
           "JOIN dok_Pozycja p ON COALESCE(p.ob_DokHanId, p.ob_DokMagId) = d.dok_Id "
           "LEFT JOIN tw__Towar t ON t.tw_Id = p.ob_TowId "  # usługi i pozycje jednorazowe nie mają kartoteki
           f"{' '.join(joins)} WHERE {' AND '.join(where)} {tail}")
    return sql.strip(), params
