@echo off
cd /d "%~dp0"
if not exist .venv\.ready (
  echo Start Game Review once first.
) else (
  .venv\Scripts\python retune.py
)
pause
