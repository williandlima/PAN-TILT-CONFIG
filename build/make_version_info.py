"""Gera o arquivo de versão do Windows usado pelo PyInstaller.

Uso: python build/make_version_info.py 0.1.0 build/work/version_info.txt
"""

import sys
from pathlib import Path

TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'CommBench'),
      StringStruct('FileDescription', 'CommBench - terminal e analisador de comunicacao'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', 'CommBench'),
      StringStruct('OriginalFilename', 'CommBench.exe'),
      StringStruct('ProductName', 'CommBench'),
      StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
"""


def main(version: str, out: str) -> None:
    parts = [int(p) for p in version.split(".")[:4] if p.isdigit()]
    parts += [0] * (4 - len(parts))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(TEMPLATE.format(t=tuple(parts), v=version), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
