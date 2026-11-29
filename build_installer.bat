@echo off
REM Builds the single installer  installer_out\UniversalTowerDefenceMacro-Setup-<version>.exe
REM Run build.bat first so dist\ holds the current exe.
setlocal
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup 6 not found. Install it from https://jrsoftware.org/isinfo.php
  exit /b 1
)
if not exist "dist\Universal Tower Defence Macro.exe" (
  echo dist\Universal Tower Defence Macro.exe is missing. Run build.bat first.
  exit /b 1
)
"%ISCC%" "installer\setup.iss" || (echo Installer build failed. & exit /b 1)
echo.
echo Installer written to installer_out\
exit /b 0
