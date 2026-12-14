@echo off
rem Inicia o CommBench (versao portatil). -I isola de outros Pythons instalados no PC.
start "" "%~dp0runtime\pythonw.exe" -I -m commbench %*
