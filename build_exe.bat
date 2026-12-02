@echo off
REM Ejecutar desde la carpeta raiz del proyecto (la que contiene "src")
call .venv\Scripts\activate
pip install -r requirements.txt pyinstaller

pyinstaller --noconsole --onedir --name IVI --paths src ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtWebEngineQuick ^
  --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.QtQuick3D ^
  --exclude-module PySide6.QtCharts ^
  --exclude-module PySide6.QtDataVisualization ^
  src\main.py

echo.
echo Listo: dist\IVI\IVI.exe
pause
