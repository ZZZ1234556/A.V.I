@echo off
chcp 65001 >nul
echo === AVI portatil: crear carpeta para USB ===
pip install pyinstaller
pyinstaller --noconfirm --windowed --name AVI main.py
rem Esta marca hace que AVI guarde todo (config, claves, modelos) junto al programa, no en el PC
echo modo portatil> dist\AVI\portable.flag
echo.
echo Listo. Copia la carpeta  dist\AVI  completa a tu USB y abre AVI.exe desde ahi.
echo (Opcional) Para no depender de que el PC tenga Ollama, copia ollama.exe a  AVI\ollama\
pause
