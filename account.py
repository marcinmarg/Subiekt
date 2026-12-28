"""Logowanie i ustawienia. Ustawienia zmienia się tylko na komputerze, na którym działa program."""
import re
import secrets
import select
import socket
import time

import pyodbc
from flask import Blueprint, abort, jsonify, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import db

bp = Blueprint("account", __name__)
_failures = {}  # adres -> (liczba nieudanych prób, czas ostatniej)
LOCK_AFTER, LOCK_SECONDS = 5, 60


def is_local():
    # sam adres nie wystarcza: nagłówek Host chroni przed DNS rebinding
    return request.remote_addr in ("127.0.0.1", "::1") and request.host.split(":")[0] in ("127.0.0.1", "localhost")


def password_hash():
    return db.load()["app"].get("password_hash", "")


def guard():
    """Uruchamiane przed każdym żądaniem."""
    if request.endpoint == "static":
        return None
    if not password_hash():  # pierwsze uruchomienie: tylko ten komputer
        if not is_local():
            abort(403)
        if request.endpoint in ("account.settings", "account.save_settings", "account.test_connection",
                                "account.find_servers", "account.find_databases"):
            return None
        return redirect("/ustawienia")
    if request.endpoint == "account.login" or session.get("ok"):
        return None
    if request.path.startswith("/api/"):
        return jsonify(error="Zaloguj się ponownie."), 401
    return redirect("/login")


def _body():
    """Tylko JSON: formularz z obcej strony tu nie przejdzie."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Nieprawidłowe dane.")
    return data


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    count, last = _failures.get(request.remote_addr, (0, 0))
    if count >= LOCK_AFTER and time.monotonic() - last < LOCK_SECONDS:
        return jsonify(error="Za dużo prób. Poczekaj minutę."), 429
    if not check_password_hash(password_hash(), str(_body().get("password", ""))):
        _failures[request.remote_addr] = (count + 1, time.monotonic())
        return jsonify(error="Złe hasło."), 401
    _failures.pop(request.remote_addr, None)
    session.clear()
    session["ok"] = True
    session.permanent = True
    return jsonify(ok=True)


@bp.post("/logout")
def logout():
    _body()
    session.clear()
    return jsonify(ok=True)


def _connection_from(data, current):
    """Ustawienia połączenia z formularza. Puste hasło = dotychczasowe."""
    out = {k: str(data.get(k) or "").strip() for k in ("server", "database", "user", "driver")}
    if not out["server"] or not out["database"]:
        raise ValueError("Podaj serwer SQL i nazwę bazy.")
    out["trusted_connection"] = "yes" if data.get("trusted_connection") else "no"
    out["password"] = str(data.get("password") or "")
    if not out["password"] and current.get("password") and out["trusted_connection"] == "no":
        # zapisanego hasła nie wysyłamy do innego serwera, np. podstawionego w sieci
        if out["server"].lower() != current.get("server", "").lower():
            raise ValueError("To inny serwer niż zapisany. Wpisz hasło SQL jeszcze raz.")
        out["password"] = current["password"]
    return out


def parse_servers(data, ip):
    """Odpowiedź usługi SQL Server Browser: b"\\x05", 2 bajty długości, "ServerName;X;InstanceName;Y;...;;"."""
    out = []
    for item in data[3:].decode("cp1250", "replace").split(";;"):
        parts = item.split(";")
        info = dict(zip(parts[::2], parts[1::2]))
        name, instance = info.get("ServerName", ""), info.get("InstanceName", "")
        if re.fullmatch(r"[\w.-]+", name) and re.fullmatch(r"[\w$#]+", instance):
            # adres IP, bo nazwy komputerów często nie działają w małych sieciach; własny komputer odwrotnie
            host = name if name.lower() == socket.gethostname().lower() else ip
            out.append({"name": name, "instance": instance,
                        "server": host if instance.upper() == "MSSQLSERVER" else f"{host}\\{instance}"})
    return out


def search_servers(seconds=3):
    """Pyta całą sieć lokalną o serwery SQL. shortcut: nie widzi innych podsieci ani serwerów z wyłączonym SQL Browser."""
    socks, found = [], {}
    try:
        own = {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        own = set()
    try:
        for ip in own | {"127.0.0.1"}:  # każda karta sieciowa osobno
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            socks.append(s)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.bind((ip, 0))
                s.sendto(b"\x02", ("127.0.0.1" if ip == "127.0.0.1" else "255.255.255.255", 1434))
            except OSError:
                continue
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            for s in select.select(socks, [], [], left)[0]:
                try:
                    data, address = s.recvfrom(65535)
                except OSError:  # Windows zgłasza tu odmowę portu
                    continue
                for x in parse_servers(data, address[0]):
                    found.setdefault((x["name"].lower(), x["instance"].lower()), x)
    finally:
        for s in socks:
            s.close()
    # w Subiekcie instancja zwykle nazywa się INSERTGT
    return sorted(found.values(), key=lambda x: ("INSERT" not in x["instance"].upper(), x["name"]))


def _types(text, label):
    parts = [p.strip() for p in str(text or "").split(",") if p.strip()]
    if not parts or not all(p.isdigit() for p in parts):
        raise ValueError(f"Typy dokumentów ({label}): liczby po przecinku.")
    return ",".join(parts)


def _addresses(port):
    name = socket.gethostname()
    try:
        ips = sorted({i[4][0] for i in socket.getaddrinfo(name, None, socket.AF_INET)})
    except OSError:
        ips = []
    return [f"http://{ip}:{port}" for ip in ips if not ip.startswith("127.")]


@bp.get("/ustawienia")
def settings():
    if not is_local():
        abort(403)
    cp = db.load()
    values = {k: cp["database"].get(k, "") for k in ("server", "database", "user", "driver", "trusted_connection")}
    return render_template("settings.html", v=values, drivers=db.drivers(), first=not password_hash(),
                           has_db_password=bool(cp["database"].get("password")),
                           sales=cp["sales"]["doc_types"], purchases=cp["purchases"]["doc_types"],
                           lan=cp["app"].get("lan") == "yes",
                           addresses=_addresses(cp["app"].get("port", "8090")))


@bp.post("/api/settings/servers")
def find_servers():
    if not is_local():
        abort(403)
    _body()
    return jsonify(search_servers())


@bp.post("/api/settings/databases")
def find_databases():
    """Bazy Subiekta na wskazanym serwerze, do których to konto ma dostęp."""
    if not is_local():
        abort(403)
    section = _connection_from({**_body(), "database": "master"}, db.load()["database"])
    try:
        conn = db.connect(section)
        try:
            rows = conn.cursor().execute(
                "SELECT name FROM sys.databases WHERE state = 0 AND HAS_DBACCESS(name) = 1"
                " AND OBJECT_ID(QUOTENAME(name) + '.dbo.dok__Dokument') IS NOT NULL ORDER BY name").fetchall()
        finally:
            conn.close()
    except pyodbc.Error as e:
        return jsonify(error=f"Nie udało się połączyć: {e}"), 400
    return jsonify([r[0] for r in rows])


@bp.post("/api/settings/test")
def test_connection():
    if not is_local():
        abort(403)
    section = _connection_from(_body(), db.load()["database"])
    try:
        conn = db.connect(section)
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM dok__Dokument").fetchone()  # czy to na pewno baza Subiekta
            admin = cur.execute("SELECT IS_SRVROLEMEMBER('sysadmin')").fetchone()[0] == 1
        finally:
            conn.close()
    except pyodbc.Error as e:
        return jsonify(error=f"Nie udało się połączyć: {e}"), 400
    message = "Połączenie działa."
    if admin:
        message += (" Uwaga: to konto ma pełne prawa do serwera SQL. Załóż konto tylko do odczytu"
                    " (plik konto_tylko_odczyt.sql).")
    return jsonify(ok=True, message=message, admin=admin)


@bp.post("/api/settings")
def save_settings():
    if not is_local():
        abort(403)
    data = _body()
    cp = db.load()
    first = not cp["app"].get("password_hash")
    cp["database"].update(_connection_from(data, cp["database"]))
    cp["sales"]["doc_types"] = _types(data.get("sales"), "sprzedaż")
    cp["purchases"]["doc_types"] = _types(data.get("purchases"), "zakupy")
    cp["app"]["lan"] = "yes" if data.get("lan") else "no"
    new = str(data.get("app_password") or "")
    if new or first:
        if len(new) < 8:
            raise ValueError("Hasło do programu musi mieć co najmniej 8 znaków.")
        cp["app"]["password_hash"] = generate_password_hash(new)
        cp["app"]["secret_key"] = secrets.token_hex(32)  # nowe hasło wylogowuje wszystkich
    db.save(cp)
    session.clear()
    session["ok"] = True
    return jsonify(ok=True, secret=bool(new))
