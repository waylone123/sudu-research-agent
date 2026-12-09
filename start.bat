@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0"
if errorlevel 1 (
    echo ERROR: Could not open the project folder.
    pause
    exit /b 1
)

if not exist "requirements.txt" (
    set "FAILURE=requirements.txt is missing. Extract the complete GitHub ZIP before running start.bat."
    goto fail
)
if not exist "app\launcher.py" (
    set "FAILURE=Application files are missing. Extract the complete GitHub ZIP before running start.bat."
    goto fail
)

set "VENV_PY=.venv\Scripts\python.exe"
set "CHECK_VERSION=import sys; sys.exit(not (sys.version_info.major == 3 and sys.version_info.minor >= 10))"

if exist "%VENV_PY%" goto check_venv
set "PYTHON_CMD="
for %%P in ("python" "py -3" "py -3.12" "py -3.10") do (
    call :use_python %%~P
    if not errorlevel 1 goto create_venv
)
set "FAILURE=Python 3.10 or later was not found via python or py. Install Python 3.12 from python.org, enable PATH or the Python launcher, and try again."
goto fail

:create_venv
echo Creating .venv with %PYTHON_CMD% ...
%PYTHON_CMD% -m venv ".venv"
if errorlevel 1 (
    set "FAILURE=Could not create .venv. Check that Python includes venv and that this folder is writable."
    goto fail
)

:check_venv
"%VENV_PY%" -c "%CHECK_VERSION%" >nul 2>&1
if errorlevel 1 (
    set "FAILURE=The existing .venv is unusable or incompatible. Rename .venv and run start.bat again to build a fresh environment."
    goto fail
)
"%VENV_PY%" --version
echo Installing dependencies from requirements.txt ...
"%VENV_PY%" -m pip --disable-pip-version-check install -r "requirements.txt"
if errorlevel 1 (
    set "FAILURE=Dependency installation failed. Check the pip output above, your internet connection, and the Python version."
    goto fail
)

echo Starting Research Desk. Keep this window open. Press Ctrl+C to stop.
"%VENV_PY%" -m app.launcher
if errorlevel 1 (
    set "FAILURE=Research Desk could not start. Check the server output above and whether another application is using port 8000."
    goto fail
)
popd
exit /b 0

:fail
echo.
echo ERROR: %FAILURE%
pause
popd
exit /b 1

:use_python
where /q %1
if errorlevel 1 exit /b 1
%* -c "%CHECK_VERSION%" >nul 2>&1
if errorlevel 1 exit /b 1
set "PYTHON_CMD=%*"
exit /b 0
