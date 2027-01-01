@echo off
setlocal
set "PYTHONPATH=%~dp0src"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -m reelsignal studio %*
exit /b %errorlevel%
:python
python -m reelsignal studio %*
exit /b %errorlevel%
