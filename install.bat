@echo off
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python est introuvable. Installe Python 3.10 ou plus recent en cochant "Add to PATH" :
    echo https://www.python.org/downloads/
    pause
    exit /b 1
)

python -c "import sys; sys.exit(sys.version_info < (3, 10))"
if errorlevel 1 (
    echo Python 3.10 ou plus recent est necessaire.
    python --version
    pause
    exit /b 1
)

rem vgamepad lance aussi l'installation du pilote ViGEmBus s'il manque : accepter la fenetre.
python -m pip install --upgrade vgamepad keyboard numpy
if errorlevel 1 (
    echo L'installation a echoue.
    pause
    exit /b 1
)

echo.
echo Installation terminee. Lance lancer.bat.
pause
