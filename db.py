"""Plik ustawień config.ini i połączenie z SQL Server."""
import configparser
import decimal
import os

import pyodbc

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVERS = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server")


def config_path():
    return os.environ.get("KAFELKI_CONFIG") or os.path.join(HERE, "config.ini")


def load():
    """Ustawienia z pliku; brakujące sekcje i wartości domyślne są uzupełnione."""
    cp = configparser.ConfigParser(interpolation=None)
    cp.read_dict({"database": {}, "app": {},
                  "sales": {"doc_types": "21,2,6,11"}, "purchases": {"doc_types": "1,5,10"}})
    cp.read(config_path(), encoding="utf-8-sig")
    return cp


def save(cp):
    path = config_path()
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        cp.write(f)
    os.replace(path + ".tmp", path)


def drivers():
    installed = pyodbc.drivers()
    return [d for d in DRIVERS if d in installed]


def _odbc(value):
    return "{" + str(value).replace("}", "}}") + "}"


def connect(section):
    if not section.get("server") or not section.get("database"):
        raise ValueError("Brak ustawień połączenia z bazą. Otwórz Ustawienia na komputerze z programem.")
    driver = section.get("driver") or next(iter(drivers()), "SQL Server")
    text = f"DRIVER={_odbc(driver)};SERVER={_odbc(section['server'])};DATABASE={_odbc(section['database'])};"
    if driver != "SQL Server":  # stary sterownik z Windows nie zna tych opcji
        text += "Encrypt=no;TrustServerCertificate=yes;"
    if section.get("trusted_connection") == "yes":
        text += "Trusted_Connection=yes;"
    else:
        text += f"UID={_odbc(section.get('user', ''))};PWD={_odbc(section.get('password', ''))};"
    return pyodbc.connect(text, timeout=15)


def run(sql, params):
    conn = connect(load()["database"])
    try:
        conn.timeout = 90
        return [[float(v) if isinstance(v, decimal.Decimal) else v for v in row]
                for row in conn.cursor().execute(sql, params).fetchall()]
    finally:
        conn.close()  # bez commit: nic nie zapisujemy w bazie
