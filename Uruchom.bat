@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul || (echo Zainstaluj Pythona 3.10 lub nowszego ze strony python.org, zaznacz "Add to PATH". & pause & exit /b 1)
python -c "import flask, pyodbc" 2>nul || python -m pip install -r requirements.txt || (echo Instalacja bibliotek nie powiodla sie. & pause & exit /b 1)
python app.py
pause
