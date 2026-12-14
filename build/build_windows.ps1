<#
  Gera o instalador do CommBench no Windows.

  Pré-requisitos (uma vez só):
    - Python 3.12 x64  (https://www.python.org — marcar "Add to PATH")
    - Inno Setup 6      (winget install JRSoftware.InnoSetup)

  Uso, na raiz do projeto:
    powershell -ExecutionPolicy Bypass -File build\build_windows.ps1

  Resultado: dist\installer\CommBench-Setup-<versão>.exe
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = (Select-String -Path pyproject.toml -Pattern '^version\s*=\s*"(.+)"').Matches[0].Groups[1].Value
Write-Host "== CommBench $version ==" -ForegroundColor DarkYellow

# 1) ambiente virtual limpo (o instalador leva só o necessário)
if (-not (Test-Path .venv-build)) { python -m venv .venv-build }
$py = ".\.venv-build\Scripts\python.exe"
& $py -m pip install --upgrade pip --quiet
& $py -m pip install -e ".[dev]" --quiet

# 2) testes: não gera instalador de versão quebrada
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Testes falharam" }

# 3) informações de versão do .exe (aparecem em Propriedades > Detalhes)
& $py build\make_version_info.py $version build\work\version_info.txt

# 4) executável (pasta dist\CommBench)
& $py -m PyInstaller build\commbench.spec --noconfirm --clean --distpath dist --workpath build\work
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

# 5) autoteste do executável empacotado (loopback, sem hardware)
$p = Start-Process -FilePath "dist\CommBench\CommBench.exe" -ArgumentList "--selftest" -Wait -PassThru
if ($p.ExitCode -ne 0) { Get-Content "$env:TEMP\commbench_selftest.log"; throw "Autoteste falhou" }
Write-Host "Autoteste do executável: OK" -ForegroundColor Green

# 6) instalador
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 não encontrado. Instale com: winget install JRSoftware.InnoSetup" }
& $iscc "/DAppVersion=$version" build\installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falhou" }

# 7) assinatura digital (opcional): defina CODESIGN_PFX e CODESIGN_PASSWORD
$setup = "dist\installer\CommBench-Setup-$version.exe"
if ($env:CODESIGN_PFX) {
  signtool sign /f $env:CODESIGN_PFX /p $env:CODESIGN_PASSWORD /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $setup
}
Write-Host "Instalador pronto: $setup" -ForegroundColor Green
