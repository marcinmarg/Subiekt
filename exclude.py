"""Firmy wykluczone ze wszystkich raportów (np. własny sklep). Lista jest w pliku wykluczone.json.

Filtr działa na gotowym SQL: każde `dok__Dokument d` i `nz__Finanse f` czyta tylko dokumenty pozostałych firm.
Nowe zapytanie musi więc używać tych aliasów (pilnuje tego test). Wyjątek oznacza się `dok__Dokument /*wszystkie*/ d`.
"""
import json
import os
import re

import db

PATH = os.path.join(db.HERE, "wykluczone.json")
MAX = 200


def load():
    if not os.path.exists(PATH):
        return []
    with open(PATH, encoding="utf-8") as f:
        return json.load(f)


def save(items):
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(PATH + ".tmp", PATH)


def clean(body):
    """[{id, active}] z przeglądarki -> {id: active}; same liczby, bo trafiają do SQL."""
    if not isinstance(body, list) or len(body) > MAX:
        raise ValueError(f"Można wykluczyć najwyżej {MAX} firm.")
    try:
        return {int(x["id"]): bool(x.get("active", True)) for x in body}
    except (TypeError, ValueError, KeyError, AttributeError):
        raise ValueError("Niepoprawna lista firm.")


def apply(sql, items=None):
    ids = ",".join(str(int(x["id"])) for x in (load() if items is None else items) if x["active"])
    if not ids:
        return sql
    sql = re.sub(r"\bdok__Dokument d\b", "(SELECT * FROM dok__Dokument WHERE dok_PlatnikId IS NULL "
                 f"OR dok_PlatnikId NOT IN ({ids})) d", sql)
    # typ obiektu 1 = kontrahent; numer pracownika albo urzędu mógłby się przypadkiem powtórzyć
    return re.sub(r"\bnz__Finanse f\b", "(SELECT * FROM nz__Finanse WHERE nzf_IdObiektu IS NULL "
                  f"OR nzf_TypObiektu <> 1 OR nzf_IdObiektu NOT IN ({ids})) f", sql)
