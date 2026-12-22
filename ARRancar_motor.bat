@echo off
cd /d "%~dp0"
title Motor perfilamiento IA
echo Arrancando motor en http://127.0.0.1:8000
echo No cierres esta ventana.
echo.
".\.venv\Scripts\python.exe" -m app.api
echo.
echo El motor se detuvo. Pulsa una tecla para cerrar.
pause
