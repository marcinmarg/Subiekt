-- Konto SQL tylko do odczytu dla programu Kafelki.
-- Uruchamia administrator w SQL Server Management Studio.
-- 1) Zmień NAZWA_BAZY na nazwę bazy Subiekta.  2) Wpisz własne, mocne hasło.
USE [master];
CREATE LOGIN kafelki WITH PASSWORD = 'WPISZ_TUTAJ_MOCNE_HASLO';
GO
USE [NAZWA_BAZY];
CREATE USER kafelki FOR LOGIN kafelki;
ALTER ROLE db_datareader ADD MEMBER kafelki;
GO
