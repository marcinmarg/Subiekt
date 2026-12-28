"""Zamówienie na najbliższe dni: ile sztuk najpewniej się sprzeda i ile trzeba dokupić.

Sposób liczenia wybrany testem na historii (13 dat wstecz, na 7 i 30 dni). Zwykła średnia z 90 dni wypadła gorzej
niż: tempo z 28, 91 i 364 dni razem, obcięte jednorazowe duże zakupy, poprawka na sezon grupy sprzed roku
i tylko towary sprzedawane w co najmniej 3 z 13 ostatnich tygodni. Dorzucanie towarów, które dziś stoją, ale szły
rok temu o tej porze, trafiało w 11-33% i dlatego go nie ma.
"""
import datetime as dt
from statistics import median

import reports
import stock

HORIZONS = (7, 14, 30)
WEIGHTS = ((28, 0.4), (91, 0.4), (364, 0.2))
LEVELS = ((8, "Pewne"), (5, "Prawdopodobne"), (3, "Niepewne"))  # w ilu z 13 tygodni towar się sprzedał
CHECKS = 3  # na tylu ostatnich okresach raport sam sprawdza swoją trafność


def history_sql(today, types):
    """Sprzedaż dzień po dniu, tyle wstecz, ile trzeba do sezonu sprzed roku i do sprawdzenia trafności."""
    since = today - dt.timedelta(days=364 + 91 + CHECKS * max(HORIZONS) + 1)
    return f"""SELECT t.tw_Symbol, ISNULL(g.grt_Nazwa, ''), d.dok_DataWyst, SUM(p.ob_IloscMag * {reports._SIGN}),
                      SUM((p.ob_WartNetto - ISNULL(p.ob_WartMag, 0)) * {reports._SIGN})
               FROM {reports._JOIN} JOIN tw__Towar t ON t.tw_Id = p.ob_TowId LEFT JOIN sl_GrupaTw g ON g.grt_Id = t.tw_IdGrupa
               WHERE d.dok_Typ IN ({reports._marks(types)}) AND d.dok_Status <> 0 AND t.tw_Rodzaj = 1
                 AND d.dok_DataWyst >= ? AND d.dok_DataWyst < ? AND t.tw_Nazwa NOT LIKE '%KAUCJA%'
               GROUP BY t.tw_Symbol, g.grt_Nazwa, d.dok_DataWyst""", [*types, since, today + dt.timedelta(days=1)]


def prepare(raw, today):
    """{symbol: (grupa, [(ile dni temu, sztuk, zysk)])}; dziś to 0."""
    out = {}
    for symbol, group, day, qty, profit in raw:
        if (qty or 0) > 0:
            out.setdefault(symbol, (group, []))[1].append(((today - day).days, float(qty), float(profit or 0)))
    return out


def _season(goods, ago, days):
    """Ile razy mocniej grupa sprzedawała w tych dniach rok temu niż w poprzedzających je 13 tygodniach."""
    ahead, before = {}, {}
    start = ago + 364  # tyle dni temu był „ten sam dzień” rok wcześniej
    for group, sales in goods.values():
        for back, qty, _ in sales:
            if start - days <= back < start:
                ahead[group] = ahead.get(group, 0) + qty
            elif start <= back < start + 91:
                before[group] = before.get(group, 0) + qty
    # 20 sztuk po obu stronach wygładza małe grupy, granice chronią przed przypadkowym skokiem
    return {g: min(1.8, max(0.6, (ahead.get(g, 0) + 20) / (before.get(g, 0) * days / 91 + 20))) for g in {*ahead, *before}}


def expected(goods, days, ago=0):
    """{symbol: (ile się sprzeda, ocena, poprawka sezonowa)} widziane `ago` dni temu, bez wiedzy o tym, co było później."""
    season, out = _season(goods, ago, days), {}
    for symbol, (group, sales) in goods.items():
        past = [(back - ago, qty) for back, qty, _ in sales if back >= ago]
        weeks = len({back // 7 for back, _ in past if back < 91})
        level = next((name for least, name in LEVELS if weeks >= least), None)
        if not level:
            continue
        pace = 0.0
        for length, weight in WEIGHTS:
            window = [qty for back, qty in past if back < length]
            if window:
                cap = max(3 * median(window), 3)  # jeden hurtowy zakup nie zawyża tempa
                pace += weight * sum(min(q, cap) for q in window) / length
        factor = season.get(group, 1.0)
        out[symbol] = (pace * days * factor, level, factor)
    return out


def accuracy(goods, days):
    """Jaka część sztuk, które raport podpowiedziałby w poprzednich okresach, naprawdę się wtedy sprzedała."""
    planned = hit = 0.0
    for i in range(1, CHECKS + 1):
        for symbol, (qty, level, _) in expected(goods, days, i * days).items():
            if level != LEVELS[-1][1]:
                sold = sum(q for back, q, _ in goods[symbol][1] if (i - 1) * days <= back < i * days)
                planned, hit = planned + round(qty), hit + min(round(qty), sold)
    return hit * 100 / planned if planned else None


def plan(raw, snapshot, today, days):
    goods = prepare(raw, today)
    items = {r["symbol"]: r for r in (dict(zip(stock.FIELDS, row)) for row in snapshot)}
    names = [name for _, name in LEVELS]
    rows, enough, no_price = [], 0, 0  # enough: regularne towary z wystarczającym zapasem
    for symbol, (qty, level, factor) in expected(goods, days).items():
        item = items.get(symbol)
        if not item:
            continue
        # shortcut: nie odejmuje otwartych zamówień do dostawców (ZD), dodać, gdy ktoś prowadzi je w Subiekcie
        free = max(float(item["stan"]) - float(item["rez"]), 0)
        need = round(round(qty) - free)
        if need <= 0:
            enough += level != names[-1]
            continue
        recent = [(q, p) for back, q, p in goods[symbol][1] if back < 91]
        unit_profit = sum(p for _, p in recent) / sum(q for q, _ in recent)
        price = float(item["cena"] or 0)
        no_price += not price
        season = "sezon" if factor >= 1.15 else "po sezonie" if factor <= 0.85 else "—"
        rows.append([level, f"{symbol} · {item['nazwa']}", item["dostawca"] or "(nieznany)", free, round(qty, 1), need,
                     round(need * price, 2), round(need * unit_profit, 2), season])
    rows.sort(key=lambda x: (names.index(x[0]), -x[7]))
    sure = [x for x in rows if x[0] != names[-1]]
    by_supplier = {}
    for x in sure:
        by_supplier[x[2]] = by_supplier.get(x[2], 0) + x[6]
    top = sorted(by_supplier.items(), key=lambda x: -x[1])[:10]
    hit = accuracy(goods, days)
    span = {7: "tydzień", 14: "dwa tygodnie", 30: "miesiąc"}[days]
    until = today + dt.timedelta(days=days)
    cost = sum(x[6] for x in sure)
    kpis = [reports.kpi("Koszt zamówienia", cost, "zł", "Pewne i prawdopodobne, według ostatnich cen zakupu netto"),
            reports.kpi("Zysk z tego towaru", sum(x[7] for x in sure), "zł", "Gdy wszystko się sprzeda, przy marży z 13 tygodni"),
            reports.kpi("Towarów do zamówienia", len(sure), "", f"Dla {enough} innych regularnie sprzedawanych zapas na półce wystarczy"),
            reports.kpi("Do rozważenia", sum(x[6] for x in rows if x not in sure), "zł",
                        f"{reports.plural(len(rows) - len(sure), 'niepewny towar', 'niepewne towary', 'niepewnych towarów')}, poza kosztem zamówienia")]
    if hit is not None:
        kpis.append(reports.kpi("Trafność ostatnio", hit, "%", f"Tyle podpowiedzianych sztuk sprzedało się w terminie ({CHECKS} poprzednie okresy)"))
    return reports.page(
        f"Zamówienie na {span} (do {until:%d.%m}): {reports.plural(len(sure), 'towar', 'towary', 'towarów')} za {reports.pl(cost)}.",
        kpis,
        reports.cols(("Pewność", None), ("Towar", None), ("Dostawca", None), ("Na stanie", "szt."), ("Powinno się sprzedać", "szt."),
                     ("Zamów", "szt."), ("Koszt", "zł"), ("Zysk", "zł"), ("Pora roku", None)), rows,
        "Wpisz w wyszukiwarkę nazwę dostawcy i pobierz jego listę do Excela. „Pewne” zamawiaj od razu, „Prawdopodobne” po rzucie oka, "
        "„Niepewne” tylko wtedy, gdy klienci pytają.",
        reports.chart("hbar", [n[:28] for n, _ in top], "zł", ("Koszt zamówienia", [v for _, v in top])),
        f"Dla {reports.plural(no_price, 'towaru', 'towarów', 'towarów')} brakuje ceny zakupu, więc koszt jest zaniżony." if no_price else "",
        how="Bierzemy tempo sprzedaży z 4 tygodni, 13 tygodni i roku, a pojedyncze hurtowe zakupy obcinamy. Poprawiamy je o to, jak grupa "
            "sprzedawała się w tych samych dniach rok temu, i odejmujemy towar na półce. „Pewne” sprzedały się w co najmniej 8 "
            "z 13 tygodni, „Prawdopodobne” w 5–7, „Niepewne” w 3–4. Rzadszych nie podpowiadamy. To wyliczenie, nie gwarancja.")
