@echo off
title CommBench - autoteste
echo Testando o CommBench (envio e recepcao em loopback, sem hardware)...
echo A janela do programa vai abrir e fechar sozinha.
echo.
"%~dp0runtime\python.exe" -I -m commbench --selftest
set RC=%ERRORLEVEL%
echo Resultado:
type "%TEMP%\commbench_selftest.log"
echo.
if %RC%==0 (echo  ==== AUTOTESTE OK ====) else (echo  ==== AUTOTESTE FALHOU - codigo %RC% ====)
echo.
pause
