"""Logowanie i ustawienia. Ustawienia zmienia się tylko na komputerze, na którym działa program."""
import secrets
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
        if request.endpoint in ("account.settings", "account.save_settings", "account.test_connection"):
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
    out["password"] = str(data.get("password") or "") or current.get("password", "")
    return out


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
