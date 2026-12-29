@echo off
rem Starts the library website on this computer and opens the browser. Close this window to stop it.
setlocal
set "HERE=%~dp0"
set "PY=%HERE%python\python.exe"
if exist "%PY%" goto run
set "PY=py"
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if not errorlevel 1 goto run
set "PY=python"
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if not errorlevel 1 goto run
echo Python was not found.
echo Unpack the "Windows embeddable package" of Python into this folder:
echo   %HERE%python
echo Without Python: open the folder 1-emergency. The pages are plain text files.
pause
exit /b 1
:run
"%PY%" "%HERE%server.py" --open %*
pause
