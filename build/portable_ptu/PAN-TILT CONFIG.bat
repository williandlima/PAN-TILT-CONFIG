@echo off
rem Inicia o PAN-TILT CONFIG (versao portatil). Aceita um projeto .ptcfg como argumento.
if exist "%~dp0montar.bat" call "%~dp0montar.bat" || exit /b 1
start "" "%~dp0runtime\pythonw.exe" -I -m commbench.ptu %*
