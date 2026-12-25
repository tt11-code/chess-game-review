@echo off
cd /d "%~dp0"
if not exist .venv\.ready (
  echo First run: setting up Python...
  py -3.12 -m venv .venv || goto fail
  .venv\Scripts\python -m pip install --require-hashes -r requirements.txt || goto fail
  echo ok> .venv\.ready
)
.venv\Scripts\python start.py || goto fail
exit /b 0
:fail
echo.
echo Could not start. See the message above.
pause
exit /b 1
