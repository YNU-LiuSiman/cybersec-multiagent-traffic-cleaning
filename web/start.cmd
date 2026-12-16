@echo off
setlocal
chcp 65001 >nul
set "args="
if "%~1"=="--no-browser" set "args=--no-browser"
cd /d "%~dp0"
if not exist "server.py" goto missing
for %%P in ("%~dp0..\.venv\Scripts\python.exe" "D:\Users\%USERNAME%\anaconda3\python.exe" "%USERPROFILE%\anaconda3\python.exe" "python.exe") do (
    "%%~P" -c "import pandas,pyarrow,sklearn,requests,scipy" >nul 2>nul
    if not errorlevel 1 (
        "%%~P" -B -u server.py %args%
        if errorlevel 1 pause
        exit /b
    )
)
:missing
echo The project files or Python dependencies are missing. See web/README.md.
pause
