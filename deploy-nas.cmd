@echo off
setlocal
where py.exe >nul 2>nul
if errorlevel 1 (
  python "%~dp0scripts\deploy_nas.py" %*
) else (
  py -3 "%~dp0scripts\deploy_nas.py" %*
)
set "deploy_result=%errorlevel%"
if "%~1"=="" if not "%deploy_result%"=="0" timeout /t 15 /nobreak >nul 2>&1
exit /b %deploy_result%
