@echo off
chcp 65001 >nul
echo.
echo ========================================
echo  Crypto Hack Bot - Installation
echo ========================================
echo.

echo [1/24] Verification de Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERREUR: Python n'est pas installe.
echo Installez Python 3.10+ depuis python.org
    pause
    exit /b 1
)
echo Python trouve.

echo.
echo [2/24] Creation du repertoire data...
if not exist data mkdir data

echo.
echo [3/24] Installation des dependances...
pip install -r requirements.txt
if errorlevel 1 (
    echo ERREUR: Impossible d'installer les dependances.
    pause
    exit /b 1
)
echo Dependances installees.

echo.
echo [4/24] Configuration...
if not exist config.json copy credentials.env.example config.json

echo.
echo ========================================
echo  Installation terminee !
echo ========================================
echo.
echo Prochaines etapes :
echo   1. Editez config.json avec vos cles API
echo   2. Lancez : python web_dashboard.py
echo      ou : python main.py
echo.
pause