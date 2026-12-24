#!/bin/bash
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q --upgrade -r requirements.txt
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
echo
echo "On your iPhone (same Wi-Fi), open:  http://${IP:-YOUR-COMPUTER-IP}:8000"
echo
python app.py
