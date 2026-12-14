@echo off
rem Cria um atalho com icone na Area de Trabalho e no Menu Iniciar apontando para esta pasta.
if exist "%~dp0montar.bat" call "%~dp0montar.bat" || exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = '%~dp0'.TrimEnd('\');" ^
  "$s = New-Object -ComObject WScript.Shell;" ^
  "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {" ^
  "  $l = $s.CreateShortcut((Join-Path $dir 'PAN-TILT CONFIG.lnk'));" ^
  "  $l.TargetPath = Join-Path $d 'runtime\pythonw.exe';" ^
  "  $l.Arguments = '-I -m commbench.ptu';" ^
  "  $l.WorkingDirectory = $d;" ^
  "  $l.IconLocation = (Join-Path $d 'runtime\Lib\site-packages\commbench\assets\pantiltconfig.ico') + ',0';" ^
  "  $l.Description = 'PAN-TILT CONFIG - configuracao e comando do PTU-D300E';" ^
  "  $l.Save() }"
echo Atalhos criados na Area de Trabalho e no Menu Iniciar.
pause
