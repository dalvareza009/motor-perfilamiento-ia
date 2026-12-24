@echo off
cd /d "%~dp0"
echo Agente de Web Scraping - Global Seguros: instalacion en este computador
echo Repositorio: https://github.com/dalvareza009/motor-perfilamiento-ia
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\preparar-equipo.ps1"
echo.
if errorlevel 1 (
  echo La preparacion fallo. Revisa el mensaje de arriba.
  pause
  exit /b 1
)
echo.
echo Siguiente paso: doble clic en ENCENDER_MOTOR.bat
echo Luego abre Chrome en http://127.0.0.1:8000
echo Instructivo: INSTALAR.md
pause
