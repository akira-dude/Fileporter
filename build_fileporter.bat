@echo off
setlocal
cd /d "%~dp0"

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

python -m PyInstaller "fileporter.spec"
if errorlevel 1 exit /b %errorlevel%

echo.
echo Build complete: dist\fileporter.exe
endlocal
