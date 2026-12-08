@echo off
cd /d "%~dp0"
rem pythonw = Python sans fenetre de console : seule l'interface s'affiche.
where pythonw >nul 2>nul
if errorlevel 1 (
    python mini_interface.py
    if errorlevel 1 pause
) else (
    start "" pythonw mini_interface.py
)
