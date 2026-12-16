"""Gera o instalador .exe do PAN-TILT CONFIG e as partes menores que 4 MB.

Pré-requisitos (Linux): makensis (pacote nsis) e x86_64-w64-mingw32-gcc
(pacote gcc-mingw-w64-x86-64). Antes, gere a pasta do programa com
    python build/make_portable.py --ptu
e o procedimento PDF em docs/procedimento/.

Uso:  python build/installer_ptu/make_installer.py
Saída: dist/PAN-TILT-CONFIG-Setup-<versão>.exe
       dist/instalador-partes/PAN-TILT-CONFIG-Setup-<versão>.parteNdeM.zip
"""
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT / "build/work/PAN-TILT-CONFIG"
WORK = ROOT / "build/work/instalador"
DIST = ROOT / "dist"
PDF = ROOT / "docs/procedimento/PTC_CONFIGURACAO-TESTE_PTU-D300E_PAN-TILT-CONFIG.pdf"
PART_BYTES = 3_800_000            # cada parte fica abaixo de 4 MB (limite do proxy)

LICENSE = [
    ("b", "TERMOS DE USO DO PAN-TILT CONFIG"),
    ("", ""),
    ("", "Leia com atenção antes de instalar."),
    ("", ""),
    ("b", "1. Uso"),
    ("", "O PAN-TILT CONFIG configura e testa o pan-tilt FLIR PTU-D300E pela porta serial. "
         "Use-o conforme o procedimento de configuração e teste (PTC) em vigor."),
    ("", ""),
    ("b", "2. Segurança"),
    ("", "O pan-tilt se move sem aviso durante o reset e os testes de posição. Mantenha a área "
         "de movimento livre de pessoas e objetos enquanto o programa estiver comunicando."),
    ("", ""),
    ("b", "3. Configuração do equipamento"),
    ("", "Os comandos DF e DS alteram e gravam a configuração do pan-tilt. Confira a folha de "
         "resultados ao final de cada execução."),
    ("", ""),
    ("b", "4. Garantia"),
    ("", "O programa é fornecido no estado em que se encontra, sem garantia de qualquer tipo. "
         "O resultado de cada execução deve ser conferido na folha de resultados."),
    ("", ""),
    ("b", "5. Componentes de terceiros"),
    ("", "Inclui Python (licença PSF), Qt for Python / PySide6 (LGPLv3) e pySerial (BSD). "
         "As licenças acompanham os arquivos instalados na pasta runtime."),
]

VERIFY_BAT = r"""@echo off
title PAN-TILT CONFIG - verificar instalacao
echo Verificando o PAN-TILT CONFIG (eco em loopback, sem hardware)...
echo A janela do programa vai abrir e fechar sozinha.
echo.
"%~dp0runtime\python.exe" -I -m commbench.ptu --selftest
set RC=%ERRORLEVEL%
echo Resultado:
type "%TEMP%\pantiltconfig_selftest.log"
echo.
if %RC%==0 (echo  ==== INSTALACAO OK ====) else (echo  ==== FALHOU - codigo %RC% ====)
echo.
pause
"""

JOIN_BAT = r"""@echo off
setlocal
title PAN-TILT CONFIG - juntar o instalador
cd /d "%~dp0"
set NOME={exe}
set N={n}
for /l %%i in (1,1,%N%) do if not exist "%NOME%.%%i" (
  echo Falta a parte %%i de %N%. Baixe e extraia todas as partes nesta pasta.
  pause & exit /b 1
)
set LISTA="%NOME%.1"
for /l %%i in (2,1,%N%) do call set LISTA=%%LISTA%%+"%NOME%.%%i"
copy /b %LISTA% "%NOME%" >nul || (echo Nao foi possivel juntar as partes. & pause & exit /b 1)
for /f "skip=1 tokens=* delims=" %%h in ('certutil -hashfile "%NOME%" SHA256') do (set HASH=%%h & goto :conf)
:conf
set HASH=%HASH: =%
if /i not "%HASH%"=="{sha}" (
  echo O instalador montado esta corrompido. Baixe as partes de novo.
  del "%NOME%" & pause & exit /b 1
)
for /l %%i in (1,1,%N%) do del "%NOME%.%%i"
echo Instalador montado e conferido: %NOME%
echo Abrindo o instalador...
start "" "%NOME%"
"""


def rtf(lines) -> str:
    def esc(s: str) -> str:
        out = []
        for ch in s:
            if ch in "\\{}":
                out.append("\\" + ch)
            elif ord(ch) > 127:
                out.append(f"\\u{ord(ch)}?")
            else:
                out.append(ch)
        return "".join(out)
    body = []
    for style, text in lines:
        body.append((r"{\b " + esc(text) + "}" if style == "b" else esc(text)) + r"\par")
    return r"{\rtf1\ansi\deff0{\fonttbl{\f0 Segoe UI;}}\f0\fs18 " + "\n".join(body) + "}"


def run(*cmd) -> None:
    print("+", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], check=True)


def main() -> None:
    version = re.search(r'APP_VERSION = "([^"]+)"',
                        (ROOT / "src/commbench/ptu/app.py").read_text(encoding="utf-8")).group(1)
    inside = SRC / "runtime/Lib/site-packages/commbench/ptu/app.py"
    if not inside.exists() or f'APP_VERSION = "{version}"' not in inside.read_text(encoding="utf-8"):
        sys.exit(f"{SRC} não é a versão {version}: rode antes  python build/make_portable.py --ptu")
    if not PDF.exists():
        sys.exit(f"falta o procedimento {PDF}")
    nums = [int(x) for x in re.findall(r"\d+", version)][:4]
    version4 = ".".join(str(x) for x in nums + [0] * (4 - len(nums)))

    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    run(sys.executable, HERE / "make_bitmaps.py", version, WORK)
    shutil.copy(ROOT / "src/commbench/assets/pantiltconfig.ico", WORK / "pantiltconfig.ico")
    shutil.copy(PDF, WORK / "procedimento.pdf")
    (WORK / "licenca.rtf").write_text(rtf(LICENSE), encoding="ascii")
    (WORK / "verificar.bat").write_bytes(VERIFY_BAT.replace("\n", "\r\n").encode("ascii"))

    # lançador nativo (ícone, versão e manifesto embutidos)
    pydll = next(p.name for p in (SRC / "runtime").glob("python3??.dll"))
    shutil.copy(HERE / "launcher.manifest", WORK / "launcher.manifest")
    (WORK / "launcher.rc").write_text(f"""#include <winver.h>
1 ICON "pantiltconfig.ico"
1 24 "launcher.manifest"
VS_VERSION_INFO VERSIONINFO
FILEVERSION {version4.replace('.', ',')}
PRODUCTVERSION {version4.replace('.', ',')}
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "041604B0"
    BEGIN
      VALUE "FileDescription", "PAN-TILT CONFIG"
      VALUE "ProductName", "PAN-TILT CONFIG"
      VALUE "FileVersion", "{version}"
      VALUE "ProductVersion", "{version}"
      VALUE "OriginalFilename", "PAN-TILT CONFIG.exe"
      VALUE "InternalName", "PAN-TILT CONFIG"
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x0416, 1200
  END
END
""", encoding="ascii")
    run("x86_64-w64-mingw32-windres", "-I", WORK, WORK / "launcher.rc", "-O", "coff", "-o", WORK / "launcher.res")
    run("x86_64-w64-mingw32-gcc", "-O2", "-municode", "-mwindows", "-s", f'-DPYDLL=L"{pydll}"',
        HERE / "launcher.c", WORK / "launcher.res", "-o", WORK / "PAN-TILT CONFIG.exe")

    DIST.mkdir(exist_ok=True)
    exe = DIST / f"PAN-TILT-CONFIG-Setup-{version}.exe"
    run("makensis", "-V2", f"-DVERSION={version}", f"-DVERSION4={version4}",
        f"-DSRCDIR={SRC}", f"-DASSETDIR={WORK}", f"-DOUTFILE={exe}", HERE / "PAN-TILT-CONFIG.nsi")

    # partes menores que 4 MB: cada uma é um zip válido com um pedaço do .exe
    data = exe.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    chunks = [data[i:i + PART_BYTES] for i in range(0, len(data), PART_BYTES)]
    n = len(chunks)
    out = DIST / "instalador-partes"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    bat = JOIN_BAT.format(exe=exe.name, n=n, sha=sha).replace("\n", "\r\n").encode("ascii")
    for i, chunk in enumerate(chunks, 1):
        zp = out / f"PAN-TILT-CONFIG-Setup-{version}.parte{i}de{n}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
            z.writestr(f"{exe.name}.{i}", chunk)
            z.writestr("JUNTAR-E-INSTALAR.bat", bat)
        assert zp.stat().st_size < 4_000_000, zp
    print(f"{exe.name}: {len(data):,} bytes, sha256 {sha}")
    print(f"{n} partes em {out} (maior: {max(p.stat().st_size for p in out.iterdir()):,} bytes)")


if __name__ == "__main__":
    main()
