@echo off
rem Inicia o CommBench PTU (versao portatil).
start "" "%~dp0runtime\pythonw.exe" -I -m commbench.ptu %*
