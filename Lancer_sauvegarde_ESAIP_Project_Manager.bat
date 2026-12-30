@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Sauvegarder_ESAIP_Project_Manager.ps1"
if errorlevel 1 (
    echo La sauvegarde a echoue.
    pause
    exit /b 1
)
echo Sauvegarde terminee.
pause
