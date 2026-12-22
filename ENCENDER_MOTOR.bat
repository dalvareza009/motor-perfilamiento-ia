@echo off
setlocal
cd /d "%~dp0"
title MOTOR http://127.0.0.1:8000
echo.
echo  Motor perfilamiento IA
echo  URL: http://127.0.0.1:8000
echo  NO CIERRES esta ventana
echo.
echo Carpeta: %CD%
echo.

if not exist "%CD%\.venv\Scripts\python.exe" (
  echo ERROR: falta .venv\Scripts\python.exe en esta carpeta.
  echo Ejecuta INSTALAR.bat o scripts\preparar-equipo.ps1
  pause
  exit /b 1
)

for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8000" ^| findstr LISTENING') do (
  echo Liberando puerto 8000 PID %%p
  taskkill /F /PID %%p >nul 2>&1
)

echo Arrancando...
echo.
start "" cmd /c "timeout /t 5 /nobreak >nul & start http://127.0.0.1:8000"
"%CD%\.venv\Scripts\python.exe" -m app.api
echo.
echo Motor detenido. Codigo %ERRORLEVEL%
pause
