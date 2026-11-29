@echo off
REM One-click entry point for the Factorio cheat/achievement patch.
REM Double-click this file, or pass flags through it from a terminal:
REM   apply-patch.cmd --status
REM   apply-patch.cmd --restore
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY (
  where python >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo   Python 3 was not found on PATH.
  echo   Install it from https://www.python.org/downloads/ and tick
  echo   "Add python.exe to PATH" during setup.
  echo.
  pause
  exit /b 1
)

REM Strip our own --no-pause so it never reaches the Python script.
set "ARGS="
set "PAUSE_AT_END=1"
for %%A in (%*) do (
  if /i "%%~A"=="--no-pause" (
    set "PAUSE_AT_END=0"
  ) else (
    set "ARGS=!ARGS! "%%~A""
  )
)

%PY% "%~dp0windows\apply_patch.py" !ARGS!
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo   Finished successfully.
) else (
  echo   Stopped with code %RC% - see the messages above.
)
echo.
if "%PAUSE_AT_END%"=="1" pause
exit /b %RC%
