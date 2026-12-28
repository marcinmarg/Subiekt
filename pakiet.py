"""Buduje dist/Kafelki.zip. Tylko pliki z listy: ustawienia, pulpit i dane firmy nigdy tam nie trafiają."""
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["app.py", "account.py", "db.py", "query.py", "stock.py", "settle.py", "reports.py", "builder.py", "exclude.py", "orders.py",
         "templates/base.html", "templates/index.html", "templates/login.html", "templates/settings.html",
         "static/chart.umd.min.js", "static/app.css", "static/app.js", "static/tiles.js", "static/builder.js", "static/presets.js", "static/trends.js", "static/exclude.js", "requirements.txt", "Uruchom.bat", "Przeczytaj_mnie.txt",
         "konto_tylko_odczyt.sql"]


def build(target=os.path.join(HERE, "dist", "Kafelki.zip")):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            z.write(os.path.join(HERE, name), "Kafelki/" + name)
    return target


if __name__ == "__main__":
    print(build())
