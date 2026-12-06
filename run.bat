@echo off
chcp 65001 > nul
pip install -r requirements.txt
playwright install chromium
start http://127.0.0.1:8765
python -m backend.app
pause
