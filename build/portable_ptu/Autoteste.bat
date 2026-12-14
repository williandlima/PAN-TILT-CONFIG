@echo off
title PAN-TILT CONFIG - autoteste
if exist "%~dp0montar.bat" call "%~dp0montar.bat" || exit /b 1
echo Testando o PAN-TILT CONFIG (eco em loopback, sem hardware)...
echo A janela vai abrir e fechar sozinha.
echo.
"%~dp0runtime\python.exe" -I -m commbench.ptu --selftest
set RC=%ERRORLEVEL%
echo Resultado:
type "%TEMP%\pantiltconfig_selftest.log"
echo.
if %RC%==0 (echo  ==== AUTOTESTE OK ====) else (echo  ==== AUTOTESTE FALHOU - codigo %RC% ====)
echo.
pause
