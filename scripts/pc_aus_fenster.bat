@echo off
cd /d "%~dp0.."
where pythonw >nul 2>&1
if errorlevel 1 (
    echo pythonw nicht gefunden. Starte mit python in dieser Konsole.
    python "%~dp0pc_aus_fenster.py"
    pause
) else (
    start "" pythonw "%~dp0pc_aus_fenster.py"
)
