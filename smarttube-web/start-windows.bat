@echo off
cd /d "%~dp0"
if not exist .venv ( py -3 -m venv .venv || python -m venv .venv )
call .venv\Scripts\activate.bat
pip install -q --upgrade -r requirements.txt
echo.
echo On your iPhone (same Wi-Fi), open:  http://YOUR-PC-IP:8000
echo (find YOUR-PC-IP with the "ipconfig" command: the IPv4 Address line)
echo.
python app.py
pause
