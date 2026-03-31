@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python not found. Install Python and add it to PATH.
    exit /b 1
)

python -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo PyInstaller not found. Run: python -m pip install pyinstaller
    exit /b 1
)

if exist "build" rmdir /s /q "build"
if exist "dist\fileporter.exe" del /q "dist\fileporter.exe"

python -m PyInstaller "fileporter.spec"
if errorlevel 1 exit /b %errorlevel%

echo.
echo Build complete: dist\fileporter.exe
endlocal
