@echo off
REM Builds "dist\Universal Tower Defence Macro.exe" with every requirement bundled.
REM Run from this folder:  build.bat
setlocal
python -m pip install --quiet -r requirements.txt pyinstaller || goto :error
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "Universal Tower Defence Macro" ^
  --add-data "app_info.json;." ^
  --collect-all pyautogui --collect-all pynput ^
  app.pyw || goto :error
echo.
echo Built: dist\Universal Tower Defence Macro.exe
echo Compute its checksum for the update manifest with:
echo   certutil -hashfile "dist\Universal Tower Defence Macro.exe" SHA256
exit /b 0
:error
echo Build failed.
exit /b 1
