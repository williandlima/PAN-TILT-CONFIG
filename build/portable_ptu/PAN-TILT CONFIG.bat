@echo off
rem Inicia o PAN-TILT CONFIG (versao portatil). Aceita um projeto .ptcfg como argumento.
start "" "%~dp0runtime\pythonw.exe" -I -m commbench.ptu %*
