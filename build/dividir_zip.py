"""Divide a versão portátil em vários zips VÁLIDOS, cada um menor que 4 MB.

Para proxies de empresa que barram downloads acima de 4 MB. Cada parte é um zip
comum com um pedaço da pasta PAN-TILT-CONFIG; descompactadas todas na MESMA
pasta de destino, elas remontam a pasta inteira. Pedaços binários de um único
zip não servem: servidores e proxies que conferem o conteúdo recusam um ".zip"
que não abre.

O único arquivo que, mesmo comprimido, passa do limite (Qt6Gui.dll) vai em
pedaços "<nome>.pedacoNN"; o montar.bat os junta com `copy /b` (nativo do
Windows) na primeira execução, chamado pelos .bat de sempre.

    python build/dividir_zip.py build/work/PAN-TILT-CONFIG build/work/partes
"""

import sys
import zipfile
import zlib
from pathlib import Path

LIMITE = 3_800_000          # tamanho máximo de cada zip (abaixo de 4 MB em qualquer convenção)
PEDACO_MAX = 2_500_000      # arquivo que comprime acima disso é cortado em pedaços crus


def _comprimido(data: bytes) -> int:
    return len(zlib.compress(data, 9))


def main(pasta: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.zip"):
        f.unlink()
    raiz = pasta.name                                   # "PAN-TILT-CONFIG"
    itens: list[tuple[str, bytes]] = []                 # (caminho no zip, conteúdo)
    montar: list[tuple[str, list[str]]] = []            # (destino, [pedaços]) relativos à pasta
    for f in sorted(p for p in pasta.rglob("*") if p.is_file()):
        rel = f.relative_to(pasta).as_posix()
        data = f.read_bytes()
        if _comprimido(data) <= PEDACO_MAX:
            itens.append((rel, data))
            continue
        n = 2
        while max(_comprimido(data[i:i + len(data) // n + 1]) for i in range(0, len(data), len(data) // n + 1)) > PEDACO_MAX:
            n += 1
        passo = len(data) // n + 1
        nomes = []
        for k, i in enumerate(range(0, len(data), passo), 1):
            nome = f"{rel}.pedaco{k:02d}"
            itens.append((nome, data[i:i + passo]))
            nomes.append(nome)
        montar.append((rel, nomes))

    # empacota do maior para o menor, no primeiro zip onde couber
    tam = {rel: _comprimido(d) + 120 + 2 * len(rel) for rel, d in itens}
    caixas: list[list[tuple[str, bytes]]] = []
    ocup: list[int] = []
    for rel, d in sorted(itens, key=lambda x: -tam[x[0]]):
        for i, o in enumerate(ocup):
            if o + tam[rel] <= LIMITE - 60_000:         # folga para cabeçalhos e o .bat
                caixas[i].append((rel, d)); ocup[i] += tam[rel]; break
        else:
            caixas.append([(rel, d)]); ocup.append(tam[rel])
    total = len(caixas)

    linhas = ["@echo off", "rem Gerado por build/dividir_zip.py: confere as partes e junta os pedacos.",
              "setlocal enabledelayedexpansion", 'cd /d "%~dp0"', "set FALTA="]
    linhas += [f'if not exist "_partes\\parte{k}.ok" set FALTA=!FALTA! {k}' for k in range(1, total + 1)]
    linhas += ['if not "!FALTA!"=="" (',
               f'  echo Faltam as partes:!FALTA! de {total}.',
               '  echo Descompacte TODAS as partes na MESMA pasta e tente de novo.',
               '  pause', '  exit /b 1', ')']
    for dest, nomes in montar:
        d = dest.replace("/", "\\")
        fontes = "+".join(f'"{n.replace("/", chr(92))}"' for n in nomes)
        linhas += [f'if not exist "{d}" (',
                   f'  copy /b {fontes} "{d}" >nul || (echo Falha ao montar {d} & pause & exit /b 1)',
                   ")",
                   f'del /q {" ".join(chr(34) + n.replace("/", chr(92)) + chr(34) for n in nomes)} 2>nul']
    linhas.append("exit /b 0")
    montar_bat = ("\r\n".join(linhas) + "\r\n").encode("ascii")

    for k, caixa in enumerate(caixas, 1):
        z = out / f"PAN-TILT-CONFIG-parte{k}de{total}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for rel, d in sorted(caixa):
                zf.writestr(f"{raiz}/{rel}", d)
            zf.writestr(f"{raiz}/_partes/parte{k}.ok", f"parte {k} de {total}\r\n")
            if k == 1:
                zf.writestr(f"{raiz}/montar.bat", montar_bat)
        assert z.stat().st_size < LIMITE, (z, z.stat().st_size)
        print(f"{z.name}: {z.stat().st_size / 1e6:.2f} MB, {len(caixa)} arquivos")
    print(f"{total} partes; arquivos em pedaços: {[d for d, _ in montar]}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
