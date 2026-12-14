@echo off
title CommBench PTU - autoteste
echo Testando o CommBench PTU (eco em loopback, sem hardware)...
echo A janela vai abrir e fechar sozinha.
echo.
"%~dp0runtime\python.exe" -I -m commbench.ptu --selftest
set RC=%ERRORLEVEL%
echo Resultado:
type "%TEMP%\commbench_ptu_selftest.log"
echo.
if %RC%==0 (echo  ==== AUTOTESTE OK ====) else (echo  ==== AUTOTESTE FALHOU - codigo %RC% ====)
echo.
pause
