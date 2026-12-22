@echo off
REM Doble clic para arrancar el motor en http://127.0.0.1:8000
REM No cierres la ventana negra mientras uses la pagina.
cd /d "%~dp0"
title Motor perfilamiento IA - http://127.0.0.1:8000
echo.
echo  Motor de perfilamiento IA
echo  URL: http://127.0.0.1:8000
echo  No cierres esta ventana.
echo.
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: falta .venv\Scripts\python.exe
  echo Crea el entorno virtual o revisa la carpeta del proyecto.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m app.api
echo.
echo El motor se detuvo (codigo %ERRORLEVEL%).
pause
