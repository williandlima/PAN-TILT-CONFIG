@echo off
rem Cria um atalho com icone na Area de Trabalho e no Menu Iniciar apontando para esta pasta.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = '%~dp0'.TrimEnd('\');" ^
  "$s = New-Object -ComObject WScript.Shell;" ^
  "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {" ^
  "  $l = $s.CreateShortcut((Join-Path $dir 'CommBench PTU.lnk'));" ^
  "  $l.TargetPath = Join-Path $d 'runtime\pythonw.exe';" ^
  "  $l.Arguments = '-I -m commbench.ptu';" ^
  "  $l.WorkingDirectory = $d;" ^
  "  $l.IconLocation = (Join-Path $d 'runtime\Lib\site-packages\commbench\assets\commbench.ico') + ',0';" ^
  "  $l.Description = 'CommBench PTU - comando do FLIR PTU-D300E';" ^
  "  $l.Save() }"
echo Atalhos criados na Area de Trabalho e no Menu Iniciar.
pause
