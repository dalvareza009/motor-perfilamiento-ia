@echo off
setlocal
cd /d "%~dp0"
title Motor perfilamiento IA - arranque
set LOG=%~dp0arranque_motor.log
echo [%date% %time%] Inicio arranque > "%LOG%"

if not exist ".venv\Scripts\python.exe" (
  echo ERROR: no existe .venv\Scripts\python.exe
  echo ERROR: no existe .venv\Scripts\python.exe >> "%LOG%"
  pause
  exit /b 1
)

del /q arranque_status.txt 2>nul

echo Verificando si ya responde http://127.0.0.1:8000 ...
".venv\Scripts\python.exe" verificar_arranque.py
if exist arranque_status.txt (
  findstr /B "OK_ROOT" arranque_status.txt >nul
  if not errorlevel 1 (
    echo Motor YA estaba arriba.
    type arranque_status.txt
    type arranque_status.txt >> "%LOG%"
    pause
    exit /b 0
  )
)

echo Arrancando motor...
echo [%date% %time%] Lanzando python -m app.api >> "%LOG%"
start "motor-perfilamiento" cmd /k "cd /d \"%~dp0\" && title Motor perfilamiento IA && echo http://127.0.0.1:8000 && \".venv\Scripts\python.exe\" -m app.api"

echo Esperando 6 segundos...
ping -n 7 127.0.0.1 >nul

del /q arranque_status.txt 2>nul
".venv\Scripts\python.exe" verificar_arranque.py
if exist arranque_status.txt (
  echo --- Resultado ---
  type arranque_status.txt
  type arranque_status.txt >> "%LOG%"
  findstr /B "OK_ROOT" arranque_status.txt >nul
  if not errorlevel 1 (
    echo MOTOR_ARRIBA=SI
    pause
    exit /b 0
  )
)

echo MOTOR_ARRIBA=NO
echo Revisa la ventana "motor-perfilamiento" o el traceback en pantalla.
echo Log: %LOG%
pause
exit /b 1
